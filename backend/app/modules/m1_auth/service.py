"""Logique métier du module m1_auth.

Règles de transaction :
  * les parcours publics ouvrent eux-mêmes leurs transactions ``auth_user`` (COMMIT avant
    le retour : le jeton créé est visible dès que le client reçoit la réponse) ;
  * les parcours authentifiés reçoivent une session ``app_user`` déjà porteuse du
    contexte tenant (``get_tenant_db``) et ne la commit jamais (cf. database.py).

Les erreurs métier sont levées en ``HTTPException`` (messages génériques, sans fuite
d'information sur l'existence d'un compte).
"""

import asyncio
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import RowMapping
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import MissingSettingError, get_settings
from app.core.database import TenantContext, auth_transaction, tenant_transaction
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    generate_token,
    hash_ip,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.core.storage import (
    StorageError,
    deposer_objet,
    lire_objet,
    lister_objets,
    supprimer_objet,
)
from app.modules.m1_auth import repository as repo
from app.modules.m1_auth import tentatives
from app.modules.m1_auth.constants import (
    CGU_VERSION,
    INVITATION_COLLABORATEUR_DUREE,
    JETON_REINITIALISATION_MDP,
    JETON_VERIFICATION_EMAIL,
    POLITIQUE_CONFIDENTIALITE_VERSION,
    REINITIALISATION_MDP_DUREE,
    RENVOI_VERIFICATION_DELAI_MIN,
    ROLE_PROPRIETAIRE,
    STATUT_CLOTURE,
    USER_AGENT_MAX_LENGTH,
    VERIFICATION_EMAIL_DUREE,
)
from app.modules.m1_auth.logo import (
    LogoFormatRefuse,
    LogoIllisible,
    LogoTropLourd,
    normaliser_logo,
)
from app.modules.m1_auth.schemas import (
    AcceptInviteRequest,
    ChangerRoleRequest,
    ClotureCompteRequest,
    ConsentementCreate,
    EntrepriseOut,
    EntrepriseUpdate,
    InviterCollaborateurRequest,
    LoginRequest,
    MembreEquipeOut,
    MeOut,
    PreferencesUpdate,
    RegisterRequest,
    RelancesConfigOut,
    RelancesConfigUpdate,
    UtilisateurOut,
)

logger = logging.getLogger(__name__)


def _refresh_duree() -> timedelta:
    return timedelta(days=get_settings().JWT_REFRESH_TOKEN_EXPIRE_DAYS)


def _http(code: int, detail: str, *, bearer: bool = False) -> HTTPException:
    return HTTPException(
        status_code=code,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"} if bearer else None,
    )


def normaliser_user_agent(user_agent: str | None) -> str | None:
    return user_agent[:USER_AGENT_MAX_LENGTH] if user_agent else None


# ---------------------------------------------------------------------------
# Inscription & vérification email (US-01)
# ---------------------------------------------------------------------------


async def _enregistrer_consentements_initiaux(
    entreprise_id: UUID, utilisateur_id: UUID, ip: str | None, user_agent: str | None
) -> None:
    """CGU + politique de confidentialité, sous ``app_user`` avec contexte tenant (US-42)."""
    ip_hash = hash_ip(ip)
    async with tenant_transaction(entreprise_id, utilisateur_id) as s:
        for type_consentement, version in (
            ("CGU", CGU_VERSION),
            ("POLITIQUE_CONFIDENTIALITE", POLITIQUE_CONFIDENTIALITE_VERSION),
        ):
            await repo.inserer_consentement(
                s, entreprise_id, utilisateur_id, type_consentement, version, ip_hash, user_agent
            )


async def register(data: RegisterRequest, *, ip: str | None, user_agent: str | None) -> str:
    """Crée compte + entreprise + jeton de vérification + consentements.

    Retourne le jeton BRUT de vérification (à envoyer par email, jamais stocké ni journalisé).
    """
    password_hash = await hash_password(data.password)
    raw_token = generate_token()
    ua = normaliser_user_agent(user_agent)

    try:
        async with auth_transaction() as s:
            entreprise_id, utilisateur_id = await repo.creer_compte(
                s, data.email, password_hash, data.nom, data.prenom
            )
            await repo.creer_jeton_auth(
                s,
                utilisateur_id,
                JETON_VERIFICATION_EMAIL,
                sha256_hex(raw_token),
                VERIFICATION_EMAIL_DUREE,
            )
    except IntegrityError as exc:
        if repo.sqlstate(exc) == repo.UNIQUE_VIOLATION:
            raise _http(status.HTTP_409_CONFLICT, "Un compte existe déjà pour cet email") from None
        raise

    # Transaction distincte (autre rôle). En cas d'échec, on retente une fois puis on
    # journalise : le compte existe, les consentements pourront être (re)postés via
    # POST /consentements après connexion.
    for tentative in (1, 2):
        try:
            await _enregistrer_consentements_initiaux(entreprise_id, utilisateur_id, ip, ua)
            break
        except Exception:
            logger.exception(
                "Consentements initiaux non enregistrés (tentative %d) utilisateur=%s",
                tentative,
                utilisateur_id,
            )
    return raw_token


async def verify_email(token: str) -> None:
    try:
        async with auth_transaction() as s:
            await repo.consommer_jeton_auth(s, sha256_hex(token), JETON_VERIFICATION_EMAIL)
    except IntegrityError as exc:
        if repo.sqlstate(exc) == repo.CHECK_VIOLATION:
            raise _http(status.HTTP_400_BAD_REQUEST, "Lien expiré ou invalide") from None
        raise


# ---------------------------------------------------------------------------
# Connexion, refresh, déconnexion (US-02)
# ---------------------------------------------------------------------------


async def login(data: LoginRequest, *, ip: str | None) -> tuple[str, int, str]:
    """Retourne ``(access_token, expires_in, refresh_token_brut)``."""
    async with auth_transaction() as s:
        user = await repo.utilisateur_par_email(s, data.email)
        # Essai compté AVANT la vérification, existant ou non (429 au-delà des seuils, DEC-075).
        await tentatives.reserver(
            s, tentatives.ARTISAN, data.email, ip, user["id"] if user else None
        )

    # Toujours un hash Argon2 vérifié, même pour un email inconnu (temps de réponse constant).
    password_ok = await verify_password(
        data.password, user["password_hash"] if user else DUMMY_PASSWORD_HASH
    )
    if user is None or not password_ok:
        raise _http(status.HTTP_401_UNAUTHORIZED, "Identifiants invalides", bearer=True)
    async with auth_transaction() as s:
        await tentatives.effacer(s, tentatives.ARTISAN, data.email, ip)
    # États vérifiés APRÈS le mot de passe : ils ne sont révélés qu'au titulaire du compte.
    if not user["email_verifie"]:
        raise _http(status.HTTP_403_FORBIDDEN, "Adresse email non vérifiée")
    if user["statut_abonnement"] == STATUT_CLOTURE:
        raise _http(status.HTTP_403_FORBIDDEN, "Compte clôturé")

    refresh_token = generate_token()
    async with auth_transaction() as s:
        await repo.creer_session(s, user["id"], sha256_hex(refresh_token), _refresh_duree())

    access_token, expires_in = create_access_token(user["id"], user["entreprise_id"], user["role"])
    return access_token, expires_in, refresh_token


async def refresh(refresh_token: str | None) -> tuple[str, int, str]:
    """Rotation du refresh token : l'ancien est invalidé, un nouveau est émis."""
    if not refresh_token:
        raise _http(status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée", bearer=True)

    nouveau = generate_token()
    async with auth_transaction() as s:
        session = await repo.rotater_session(
            s, sha256_hex(refresh_token), sha256_hex(nouveau), _refresh_duree()
        )
    if session is None:
        raise _http(status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée", bearer=True)

    access_token, expires_in = create_access_token(
        session["utilisateur_id"], session["entreprise_id"], session["role"]
    )
    return access_token, expires_in, nouveau


async def logout(refresh_token: str | None) -> None:
    """Révocation idempotente : aucune erreur si la session est absente ou inconnue."""
    if not refresh_token:
        return
    async with auth_transaction() as s:
        await repo.revoquer_session(s, sha256_hex(refresh_token))


# ---------------------------------------------------------------------------
# Mot de passe oublié (US-02)
# ---------------------------------------------------------------------------


async def forgot_password(email: str) -> str | None:
    """Retourne le jeton BRUT de réinitialisation, ou ``None`` si aucun compte actif.

    L'appelant répond identiquement dans les deux cas (anti-énumération).
    """
    async with auth_transaction() as s:
        user = await repo.utilisateur_par_email(s, email)
        if user is None or user["statut_abonnement"] == STATUT_CLOTURE:
            return None
        raw_token = generate_token()
        await repo.creer_jeton_auth(
            s,
            user["id"],
            JETON_REINITIALISATION_MDP,
            sha256_hex(raw_token),
            REINITIALISATION_MDP_DUREE,
        )
    return raw_token


async def resend_verification(email: str) -> str | None:
    """Retourne un nouveau jeton BRUT de vérification, ou ``None``.

    ``None`` : compte inconnu, déjà vérifié, clôturé, ou renvoi demandé moins de
    ``RENVOI_VERIFICATION_DELAI_MIN`` après le précédent jeton. L'appelant répond
    identiquement dans tous les cas (anti-énumération). Le jeton précédent, s'il était
    encore valide, est invalidé dans la même transaction (cf. DEC-013).
    """
    async with auth_transaction() as s:
        user = await repo.utilisateur_par_email(s, email)
        if user is None or user["email_verifie"] or user["statut_abonnement"] == STATUT_CLOTURE:
            return None
        raw_token = generate_token()
        jeton_id = await repo.renouveler_jeton_auth(
            s,
            user["id"],
            JETON_VERIFICATION_EMAIL,
            sha256_hex(raw_token),
            VERIFICATION_EMAIL_DUREE,
            RENVOI_VERIFICATION_DELAI_MIN,
        )
    return raw_token if jeton_id is not None else None


async def reset_password(token: str, nouveau_mot_de_passe: str) -> None:
    # Le mot de passe est déjà validé par Pydantic AVANT d'arriver ici : un mot de passe
    # trop court ne « brûle » donc jamais le jeton.
    password_hash = await hash_password(nouveau_mot_de_passe)
    try:
        async with auth_transaction() as s:
            utilisateur_id = await repo.consommer_jeton_auth(
                s, sha256_hex(token), JETON_REINITIALISATION_MDP, password_hash
            )
            # Un nouveau mot de passe coupe toutes les sessions existantes.
            await repo.revoquer_sessions_utilisateur(s, utilisateur_id)
            await repo.effacer_tentatives_utilisateur(s, utilisateur_id)
    except IntegrityError as exc:
        if repo.sqlstate(exc) == repo.CHECK_VIOLATION:
            raise _http(status.HTTP_400_BAD_REQUEST, "Lien expiré ou invalide") from None
        raise


# ---------------------------------------------------------------------------
# Profil (app_user + FORCE RLS)
# ---------------------------------------------------------------------------


async def get_me(s: AsyncSession, ctx: TenantContext) -> MeOut:
    utilisateur = await repo.lire_utilisateur(s, ctx.utilisateur_id)
    entreprise = await repo.lire_entreprise(s, ctx.entreprise_id)
    if utilisateur is None or entreprise is None:
        # JWT valide mais compte introuvable sous RLS (ex. compte supprimé) : fail-closed.
        raise _http(status.HTTP_401_UNAUTHORIZED, "Authentification requise", bearer=True)
    return MeOut(
        utilisateur=UtilisateurOut.model_validate(utilisateur),
        entreprise=EntrepriseOut.model_validate(entreprise),
    )


async def update_preferences(
    s: AsyncSession, ctx: TenantContext, data: PreferencesUpdate
) -> UtilisateurOut:
    row = await repo.maj_preferences_utilisateur(
        s, ctx.utilisateur_id, notifications_email_actives=data.notifications_email_actives
    )
    if row is None:
        raise _http(status.HTTP_401_UNAUTHORIZED, "Authentification requise", bearer=True)
    return UtilisateurOut.model_validate(row)


async def purger_fichiers_entreprise_s3(entreprise_id: UUID) -> int:
    """Supprime sur S3 tous les logos (`medias/{eid}/`, y compris les anciens remplacés,
    DEC-034) et les audios (`audios/{eid}/`) de l'entreprise clôturée (US-46).
    Ne touche JAMAIS aux PDF validés (`pdfs/{eid}/`, conservation légale 10 ans)."""
    reglages = get_settings()
    prefixes = (
        f"{reglages.S3_PREFIX_MEDIAS}{entreprise_id}/",
        f"{reglages.S3_PREFIX_AUDIOS}{entreprise_id}/",
    )
    supprimes = 0
    for prefixe in prefixes:
        try:
            objets = await lister_objets(prefixe)
        except (StorageError, MissingSettingError):
            logger.warning("Purge S3 impossible pour le préfixe %s", prefixe)
            continue
        for obj in objets:
            try:
                await supprimer_objet(obj.cle)
                supprimes += 1
            except StorageError:
                logger.warning("Suppression S3 impossible pour %s", obj.cle)
    return supprimes


async def exporter_donnees(s: AsyncSession, ctx: TenantContext) -> tuple[str, bytes]:
    """Export complet des données de l'entreprise au format ZIP (US-46, art. 20 RGPD)."""
    if ctx.role != ROLE_PROPRIETAIRE:
        raise _http(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire de l'entreprise")

    from datetime import datetime

    from app.modules.m1_auth.constants import FUSEAU_LEGAL
    from app.modules.m1_auth.export_rgpd import construire_archive_rgpd
    from app.modules.m3_catalogue import contrat as m3
    from app.modules.m4_clients import contrat as m4
    from app.modules.m5_devis import contrat as m5
    from app.modules.m10_facturation import contrat as m10

    moi = await get_me(s, ctx)
    consentements = [
        {
            "id": str(c["id"]),
            "type_consentement": c["type_consentement"],
            "version_document": c["version_document"],
            "accepte_le": c["accepte_le"].isoformat(),
            "revoque_le": c["revoque_le"].isoformat() if c["revoque_le"] else None,
        }
        for c in await repo.lister_consentements(s, ctx.utilisateur_id)
    ]
    catalogue = await m3.exporter_catalogue(s)
    clients = await m4.exporter_clients(s)
    devis = await m5.exporter_devis(s)
    factures = await m10.exporter_factures(s)
    archive = construire_archive_rgpd(
        utilisateur=moi.utilisateur.model_dump(mode="json"),
        entreprise=moi.entreprise.model_dump(mode="json"),
        consentements=consentements,
        catalogue=catalogue,
        clients=clients,
        devis=devis,
        factures=factures,
    )
    nom = f"export-rudder-{datetime.now(FUSEAU_LEGAL).date().isoformat()}.zip"
    return nom, archive


async def cloturer_mon_compte(
    s: AsyncSession, ctx: TenantContext, data: ClotureCompteRequest
) -> None:
    """Clôture et anonymisation par l'artisan propriétaire (US-46). Mot de passe exigé."""
    if ctx.role != ROLE_PROPRIETAIRE:
        raise _http(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire de l'entreprise")
    empreinte = await repo.lire_password_hash(s, ctx.utilisateur_id)
    if empreinte is None or not await verify_password(data.mot_de_passe, empreinte):
        raise _http(status.HTTP_401_UNAUTHORIZED, "Mot de passe incorrect")
    try:
        await repo.cloturer_mon_compte(s)
    except IntegrityError as exc:
        if repo.sqlstate(exc) == repo.CHECK_VIOLATION:
            raise _http(status.HTTP_409_CONFLICT, "Compte déjà clôturé") from None
        raise


async def update_entreprise(
    s: AsyncSession, ctx: TenantContext, data: EntrepriseUpdate
) -> EntrepriseOut:
    if ctx.role != ROLE_PROPRIETAIRE:
        raise _http(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire de l'entreprise")

    champs: Mapping[str, Any] = data.model_dump(exclude_unset=True)
    if not champs:
        row = await repo.lire_entreprise(s, ctx.entreprise_id)
    else:
        try:
            row = await repo.modifier_entreprise(s, ctx.entreprise_id, champs)
        except IntegrityError as exc:
            state = repo.sqlstate(exc)
            if state == repo.UNIQUE_VIOLATION:
                raise _http(status.HTTP_409_CONFLICT, "Ce SIRET est déjà utilisé") from None
            if state == repo.CHECK_VIOLATION and "ck_entreprise_franchise" in str(exc.orig):
                raise _http(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    "Le régime FRANCHISE_BASE exclut un taux de TVA non nul "
                    "et un numéro de TVA intracommunautaire",
                ) from None
            raise
    if row is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Entreprise introuvable")
    return EntrepriseOut.model_validate(row)


# ---------------------------------------------------------------------------
# Logo de l'entreprise (US-04, DEC-034)
# ---------------------------------------------------------------------------

_TYPES_LOGO = {"png": "image/png", "jpg": "image/jpeg"}
_STOCKAGE_INDISPONIBLE = "Stockage des fichiers indisponible : réessayez dans un instant."


@dataclass(frozen=True, slots=True)
class Logo:
    contenu: bytes
    type_mime: str


def prefixe_logo(entreprise_id: UUID) -> str:
    """Dossier S3 des logos d'une entreprise : la clé dérive toujours du contexte tenant."""
    return f"{get_settings().S3_PREFIX_MEDIAS}{entreprise_id}/logo/"


async def lire_logo(entreprise_id: UUID, cle: str) -> Logo:
    """Relit le logo ``cle`` ; refuse une clé hors du dossier de l'entreprise ``entreprise_id``
    (défense en profondeur : la clé provient déjà d'une ligne lue sous RLS)."""
    # Forme exacte d'une clé posée par `deposer_logo` : ni « .. », ni sous-dossier.
    forme = re.escape(prefixe_logo(entreprise_id)) + r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
    trouve = re.fullmatch(forme + r"\.(png|jpg)", cle)
    if trouve is None:
        raise ValueError("Clé de logo étrangère à l'entreprise")
    return Logo(await lire_objet(cle), _TYPES_LOGO[trouve.group(1)])


async def deposer_logo(s: AsyncSession, ctx: TenantContext, contenu: bytes) -> EntrepriseOut:
    """Normalise, dépose sur S3 sous une clé neuve, puis pointe `logo_url` dessus. L'ancien
    objet reste en place : un devis validé fige la clé de son logo (RG_05, DEC-034)."""
    if ctx.role != ROLE_PROPRIETAIRE:
        raise _http(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire de l'entreprise")
    return await deposer_logo_entreprise(s, ctx.entreprise_id, contenu)


async def deposer_logo_entreprise(
    s: AsyncSession, entreprise_id: UUID, contenu: bytes
) -> EntrepriseOut:
    """Dépôt du logo de `entreprise_id` (artisan propriétaire, ou équipe pour un pilote :
    contrat du back-office). Mêmes contrôles et même clé neuve dans les deux cas."""
    try:
        logo = await asyncio.to_thread(normaliser_logo, contenu)
    except LogoTropLourd as exc:
        raise _http(status.HTTP_413_CONTENT_TOO_LARGE, str(exc)) from None
    except LogoFormatRefuse as exc:
        raise _http(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    except LogoIllisible as exc:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    cle = f"{prefixe_logo(entreprise_id)}{uuid4()}.{logo.extension}"
    try:
        await deposer_objet(cle, logo.contenu, logo.type_mime)
    except (StorageError, MissingSettingError):
        logger.exception("Dépôt du logo impossible")
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None
    row = await repo.definir_logo(s, entreprise_id, cle)
    if row is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Entreprise introuvable")
    return EntrepriseOut.model_validate(row)


async def retirer_logo(s: AsyncSession, ctx: TenantContext) -> EntrepriseOut:
    """Efface `logo_url` sans supprimer l'objet S3 (devis validés qui le citent, RG_05)."""
    if ctx.role != ROLE_PROPRIETAIRE:
        raise _http(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire de l'entreprise")
    row = await repo.definir_logo(s, ctx.entreprise_id, None)
    if row is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Entreprise introuvable")
    return EntrepriseOut.model_validate(row)


async def logo_courant(s: AsyncSession, ctx: TenantContext) -> Logo:
    entreprise = await repo.lire_entreprise(s, ctx.entreprise_id)
    cle = entreprise["logo_url"] if entreprise else None
    if not cle:
        raise _http(status.HTTP_404_NOT_FOUND, "Aucun logo")
    try:
        return await lire_logo(ctx.entreprise_id, cle)
    except (StorageError, MissingSettingError):
        logger.exception("Lecture du logo impossible")
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None


# ---------------------------------------------------------------------------
# Consentements RGPD (US-42)
# ---------------------------------------------------------------------------


async def lister_consentements(s: AsyncSession, ctx: TenantContext) -> list[RowMapping]:
    return await repo.lister_consentements(s, ctx.utilisateur_id)


async def retirer_consentement_dictee(s: AsyncSession, ctx: TenantContext) -> list[RowMapping]:
    """Retrait du consentement à la dictée (RGPD art. 7.3) : aussi simple que de le donner,
    sans effet sur le reste du compte. L'historique est conservé ; un nouveau consentement
    peut être donné plus tard. CGU et politique de confidentialité ne se retirent qu'avec la
    clôture du compte (US-46)."""
    if await repo.revoquer_consentements(s, ctx.utilisateur_id, "TRAITEMENT_VOCAL_IA") == 0:
        raise _http(
            status.HTTP_409_CONFLICT, "Aucun consentement à la dictée en cours : rien à retirer."
        )
    return await repo.lister_consentements(s, ctx.utilisateur_id)


async def enregistrer_consentement(
    s: AsyncSession,
    ctx: TenantContext,
    data: ConsentementCreate,
    *,
    ip: str | None,
    user_agent: str | None,
) -> RowMapping:
    return await repo.inserer_consentement(
        s,
        ctx.entreprise_id,
        ctx.utilisateur_id,
        data.type_consentement,
        data.version_document,
        hash_ip(ip),
        normaliser_user_agent(user_agent),
    )


# ---------------------------------------------------------------------------
# US-03 : Équipe multi-utilisateurs
# ---------------------------------------------------------------------------


async def lister_equipe(s: AsyncSession, ctx: TenantContext) -> list[MembreEquipeOut]:
    rows = await repo.lister_membres_equipe(s, ctx.entreprise_id)
    return [MembreEquipeOut.model_validate(r) for r in rows]


_RESERVE_PROPRIETAIRE = "Réservé au propriétaire de l'entreprise"


async def inviter_membre(
    s: AsyncSession, ctx: TenantContext, data: InviterCollaborateurRequest
) -> tuple[MembreEquipeOut, str, str]:
    """Invite un collaborateur (PROPRIETAIRE uniquement). Retourne (membre, token_brut, nom_ent)."""
    if ctx.role != ROLE_PROPRIETAIRE:
        raise _http(status.HTTP_403_FORBIDDEN, _RESERVE_PROPRIETAIRE)
    entreprise = await repo.lire_entreprise(s, ctx.entreprise_id)
    nom_ent = (
        str(entreprise["nom_commercial"])
        if entreprise and entreprise["nom_commercial"]
        else "votre entreprise"
    )
    raw_token = generate_token()
    try:
        uid = await repo.inviter_collaborateur(
            s,
            email=str(data.email),
            nom=data.nom,
            prenom=data.prenom,
            role=data.role,
            token_hash=sha256_hex(raw_token),
            duree=INVITATION_COLLABORATEUR_DUREE,
        )
    except IntegrityError as exc:
        if repo.sqlstate(exc) == repo.UNIQUE_VIOLATION:
            raise _http(status.HTTP_409_CONFLICT, "Un compte existe déjà pour cet email") from None
        raise
    except DBAPIError as exc:
        if repo.sqlstate(exc) == "42501":
            raise _http(status.HTTP_403_FORBIDDEN, _RESERVE_PROPRIETAIRE) from None
        raise
    membres = await repo.lister_membres_equipe(s, ctx.entreprise_id)
    cree = next((m for m in membres if m["id"] == uid), None)
    if cree is None:
        raise _http(status.HTTP_500_INTERNAL_SERVER_ERROR, "Membre créé introuvable")
    return MembreEquipeOut.model_validate(cree), raw_token, nom_ent


async def changer_role_membre(
    s: AsyncSession, ctx: TenantContext, utilisateur_id: UUID, data: ChangerRoleRequest
) -> MembreEquipeOut:
    if ctx.role != ROLE_PROPRIETAIRE:
        raise _http(status.HTTP_403_FORBIDDEN, _RESERVE_PROPRIETAIRE)
    try:
        row = await repo.modifier_role_utilisateur(s, utilisateur_id, data.role)
    except DBAPIError as exc:
        code = repo.sqlstate(exc)
        if code == "42501":
            raise _http(status.HTTP_403_FORBIDDEN, _RESERVE_PROPRIETAIRE) from None
        if code == "P0002":
            raise _http(status.HTTP_404_NOT_FOUND, "Membre introuvable") from None
        if code == repo.CHECK_VIOLATION:
            raise _http(
                status.HTTP_409_CONFLICT,
                "Impossible de rétrograder le dernier propriétaire actif.",
            ) from None
        raise
    return MembreEquipeOut.model_validate(row)


async def revoquer_membre(s: AsyncSession, ctx: TenantContext, utilisateur_id: UUID) -> None:
    if ctx.role != ROLE_PROPRIETAIRE:
        raise _http(status.HTTP_403_FORBIDDEN, _RESERVE_PROPRIETAIRE)
    try:
        await repo.revoquer_collaborateur(s, utilisateur_id)
    except DBAPIError as exc:
        code = repo.sqlstate(exc)
        if code == "42501":
            raise _http(status.HTTP_403_FORBIDDEN, _RESERVE_PROPRIETAIRE) from None
        if code == "P0002":
            raise _http(status.HTTP_404_NOT_FOUND, "Membre introuvable") from None
        if code == repo.CHECK_VIOLATION:
            raise _http(
                status.HTTP_409_CONFLICT,
                "Impossible de retirer le dernier propriétaire actif.",
            ) from None
        raise


async def accepter_invitation(
    s_data: AcceptInviteRequest, *, ip: str | None, user_agent: str | None
) -> None:
    password_hash = await hash_password(s_data.nouveau_mot_de_passe)
    token_hash = sha256_hex(s_data.token)
    try:
        async with auth_transaction() as s:
            row = await repo.accepter_invitation_collaborateur(s, token_hash, password_hash)
            entreprise_id = UUID(str(row["entreprise_id"]))
            utilisateur_id = UUID(str(row["utilisateur_id"]))
    except DBAPIError as exc:
        if repo.sqlstate(exc) == repo.CHECK_VIOLATION:
            raise _http(status.HTTP_400_BAD_REQUEST, "Invitation invalide ou expirée") from None
        raise
    await _enregistrer_consentements_initiaux(
        entreprise_id, utilisateur_id, ip, normaliser_user_agent(user_agent)
    )


# ---------------------------------------------------------------------------
# US-37 : Configuration des relances automatiques
# ---------------------------------------------------------------------------


async def get_relances_config(s: AsyncSession, ctx: TenantContext) -> RelancesConfigOut:
    row = await repo.lire_relances_entreprise(s, ctx.entreprise_id)
    if row is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Entreprise introuvable")
    return RelancesConfigOut.model_validate(row)


async def update_relances_config(
    s: AsyncSession, ctx: TenantContext, data: RelancesConfigUpdate
) -> RelancesConfigOut:
    if ctx.role != ROLE_PROPRIETAIRE:
        raise _http(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire de l'entreprise")
    champs = data.model_dump(exclude_unset=True)
    if not champs:
        return await get_relances_config(s, ctx)
    row = await repo.modifier_relances_entreprise(s, ctx.entreprise_id, champs)
    if row is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Entreprise introuvable")
    return RelancesConfigOut.model_validate(row)
