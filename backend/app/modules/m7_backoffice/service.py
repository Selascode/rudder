"""Back-office M7 (US-47, US-48, US-49, DEC-046).

Toujours sous ``backoffice_user``, dans la transaction de la requête : chaque action de
l'équipe et son entrée de `journal_administration` sont validées ou annulées ensemble.
Les données des autres modules passent par leurs contrats (m1, m2, m3, m5) ; aucune table
métier n'est écrite ici.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from html import escape
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import cibler_entreprise
from app.core.mail import EmailSender, OutgoingEmail
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    generate_token,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.modules.m1_auth import contrat_backoffice as comptes
from app.modules.m2_ia import contrat as dictees
from app.modules.m3_catalogue import contrat as catalogue
from app.modules.m5_devis import contrat as devis
from app.modules.m7_backoffice import repository as repo
from app.modules.m7_backoffice import totp
from app.modules.m7_backoffice.schemas import (
    AbonnementOut,
    AbonnementStripeBoOut,
    AbonnementUpdate,
    CatalogueMetierBoOut,
    ChangementAbonnement,
    ChargerCatalogueMetierRequest,
    CloturePiloteRequest,
    ConnexionEquipe,
    ContacterPiloteOut,
    ContacterPiloteRequest,
    EntreeJournal,
    ErreurImportOut,
    ImportCatalogueOut,
    MembreEquipeDetailOut,
    MembreOut,
    Metriques,
    MetriquesPilote,
    NotificationBoOut,
    NotificationsBoListeOut,
    PiloteCreate,
    PiloteDetail,
    PiloteOut,
    PiloteResume,
    ProfilEquipeUpdate,
    ResultatCatalogueMetierBoOut,
    SignalementIAOut,
)
from app.modules.m7_backoffice.securite import Membre
from app.modules.m11_abonnement import contrat as abonnement_stripe

# Actions du journal (varchar(40) du MPD).
ONBOARDING_PILOTE = "ONBOARDING_PILOTE"
INVITATION_PILOTE = "INVITATION_PILOTE"
LOGO_PILOTE = "LOGO_PILOTE"
CATALOGUE_PILOTE = "CATALOGUE_PILOTE"
CATALOGUE_METIER_PILOTE = "CATALOGUE_METIER_PILOTE"
CHANGEMENT_ABONNEMENT = "CHANGEMENT_ABONNEMENT"

_CENTIEME = Decimal("0.01")
_FENETRE_ACTIVITE = timedelta(days=30)


def _http(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _introuvable() -> HTTPException:
    return _http(status.HTTP_404_NOT_FOUND, "Pilote introuvable")


# ---------------------------------------------------------------------------
# Connexion de l'équipe (mot de passe + TOTP)
# ---------------------------------------------------------------------------


def _refus_connexion() -> HTTPException:
    # Message unique : ni l'existence du compte, ni le facteur en échec ne sont révélés.
    return _http(status.HTTP_401_UNAUTHORIZED, "Identifiants ou code invalides")


async def connecter(s: AsyncSession, data: ConnexionEquipe) -> UUID:
    """Membre authentifié par mot de passe ET code TOTP. Un code déjà utilisé (même pas ou
    pas antérieur) est refusé : un code intercepté ne se rejoue pas."""
    membre = await repo.membre_par_email(s, data.email)
    if membre is None:
        await verify_password(data.mot_de_passe, DUMMY_PASSWORD_HASH)  # temps constant
        raise _refus_connexion()
    mot_de_passe_ok = await verify_password(data.mot_de_passe, membre["password_hash"])
    if not (mot_de_passe_ok and membre["actif"]):
        raise _refus_connexion()
    if get_settings().BACKOFFICE_TOTP_REQUIS:
        if not data.code_totp:
            raise _refus_connexion()
        pas_totp = totp.verifier(membre["totp_secret"], data.code_totp)
        if pas_totp is None:
            raise _refus_connexion()
        dernier = membre["dernier_pas_totp"]
        if dernier is not None and pas_totp <= dernier:
            raise _refus_connexion()
        await repo.noter_connexion(s, membre["id"], pas_totp)
    identifiant = membre["id"]
    if not isinstance(identifiant, UUID):
        raise TypeError("UUID attendu")
    return identifiant


# ---------------------------------------------------------------------------
# Pilotes (US-47)
# ---------------------------------------------------------------------------


def _pilote_out(p: comptes.Pilote) -> PiloteOut:
    return PiloteOut.model_validate(p)


async def _pilote_modifiable(s: AsyncSession, entreprise_id: UUID) -> comptes.Pilote:
    pilote = await comptes.lire_pilote(s, entreprise_id)
    if pilote is None:
        raise _introuvable()
    if pilote.statut_abonnement == "CLOTURE":
        raise _http(status.HTTP_409_CONFLICT, "Compte clôturé : aucune modification possible")
    return pilote


async def _jeton_activation(s: AsyncSession, entreprise_id: UUID) -> tuple[str, str]:
    """(jeton brut pour l'email, adresse du titulaire) ; seule l'empreinte est stockée."""
    brut = generate_token()
    email = await comptes.creer_jeton_activation(
        s, entreprise_id, sha256_hex(brut), get_settings().PILOTE_ACTIVATION_HEURES
    )
    return brut, email


async def creer_pilote(
    s: AsyncSession, membre: Membre, data: PiloteCreate
) -> tuple[PiloteOut, str, str]:
    """Compte pilote, invitation (72 h) et journal (doc 04, flux 8). Retourne la fiche, le
    jeton brut et l'adresse à laquelle l'envoyer, une fois la transaction validée."""
    try:
        cree = await comptes.creer_compte_pilote(
            s,
            entreprise=data.entreprise.model_dump(exclude_unset=True),
            email=str(data.email),
            nom=data.nom,
            prenom=data.prenom,
        )
    except comptes.EmailDejaUtilise:
        raise _http(status.HTTP_409_CONFLICT, "Cet email a déjà un compte Rudder") from None
    except comptes.SiretDejaUtilise:
        raise _http(status.HTTP_409_CONFLICT, "Ce SIRET est déjà utilisé") from None
    except comptes.ProfilIncoherent:
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Le régime FRANCHISE_BASE exclut un taux de TVA non nul "
            "et un numéro de TVA intracommunautaire",
        ) from None
    brut, email = await _jeton_activation(s, cree.entreprise_id)
    await repo.journaliser(
        s,
        membre_id=membre.id,
        entreprise_id=cree.entreprise_id,
        action=ONBOARDING_PILOTE,
        details={"profil_complet": cree.profil_complet},
    )
    pilote = await comptes.lire_pilote(s, cree.entreprise_id)
    if pilote is None:  # pragma: no cover - créé dans cette transaction
        raise _introuvable()
    return _pilote_out(pilote), brut, email


async def renvoyer_invitation(
    s: AsyncSession, membre: Membre, entreprise_id: UUID
) -> tuple[str, str]:
    await _pilote_modifiable(s, entreprise_id)
    try:
        brut, email = await _jeton_activation(s, entreprise_id)
    except comptes.EntrepriseIntrouvable:
        raise _http(
            status.HTTP_409_CONFLICT, "Ce compte est déjà activé : aucune invitation à renvoyer"
        ) from None
    await repo.journaliser(
        s, membre_id=membre.id, entreprise_id=entreprise_id, action=INVITATION_PILOTE, details={}
    )
    return brut, email


async def cloturer_pilote(
    s: AsyncSession, membre: Membre, entreprise_id: UUID, data: CloturePiloteRequest
) -> PiloteOut:
    """Clôture et anonymisation RGPD d'un pilote par l'équipe (US-46, journalisé en SQL)."""
    try:
        cloture = await comptes.cloturer_pilote(
            s, entreprise_id, membre_id=membre.id, motif=data.motif
        )
    except comptes.EntrepriseIntrouvable:
        raise _introuvable() from None
    except comptes.AbonnementCloture:
        raise _http(status.HTTP_409_CONFLICT, "Ce compte est déjà clôturé") from None
    return _pilote_out(cloture)


async def deposer_logo(
    s: AsyncSession, membre: Membre, entreprise_id: UUID, contenu: bytes
) -> PiloteOut:
    await _pilote_modifiable(s, entreprise_id)
    await comptes.deposer_logo_pilote(s, entreprise_id, contenu)
    await repo.journaliser(
        s, membre_id=membre.id, entreprise_id=entreprise_id, action=LOGO_PILOTE, details={}
    )
    pilote = await comptes.lire_pilote(s, entreprise_id)
    if pilote is None:  # pragma: no cover
        raise _introuvable()
    return _pilote_out(pilote)


async def importer_catalogue(
    s: AsyncSession, membre: Membre, entreprise_id: UUID, contenu: bytes
) -> ImportCatalogueOut:
    """Catalogue de départ (US-47) : import m3, écrit pour CE pilote (contexte posé dans la
    transaction). Le journal ne garde que les nombres, jamais les désignations ni les prix."""
    await _pilote_modifiable(s, entreprise_id)
    await cibler_entreprise(s, entreprise_id)
    resultat = await catalogue.importer_catalogue(s, contenu)
    await repo.journaliser(
        s,
        membre_id=membre.id,
        entreprise_id=entreprise_id,
        action=CATALOGUE_PILOTE,
        details={
            "nb_importees": resultat.nb_importees,
            "nb_mises_a_jour": resultat.nb_mises_a_jour,
            "nb_erreurs": len(resultat.erreurs),
        },
    )
    return ImportCatalogueOut(
        nb_importees=resultat.nb_importees,
        nb_mises_a_jour=resultat.nb_mises_a_jour,
        erreurs=[
            ErreurImportOut(numero_ligne=e.numero_ligne, motif_rejet=e.motif_rejet)
            for e in resultat.erreurs
        ],
    )


def lister_metiers_catalogue() -> list[CatalogueMetierBoOut]:
    """Catalogues types BTP disponibles pour un nouveau pilote (US-26, B02)."""
    return [
        CatalogueMetierBoOut(
            code=m.code,
            libelle=m.libelle,
            description=m.description,
            nb_prestations=m.nb_prestations,
            exemples=m.exemples,
        )
        for m in catalogue.lister_metiers()
    ]


async def charger_catalogue_metier(
    s: AsyncSession,
    membre: Membre,
    entreprise_id: UUID,
    data: ChargerCatalogueMetierRequest,
) -> ResultatCatalogueMetierBoOut:
    """Charge un catalogue de départ par métier pour un pilote (US-26, B02), sans prix (RG_02)."""
    await _pilote_modifiable(s, entreprise_id)
    await cibler_entreprise(s, entreprise_id)
    resultat = await catalogue.charger_catalogue_metier(s, data.metier)
    await repo.journaliser(
        s,
        membre_id=membre.id,
        entreprise_id=entreprise_id,
        action=CATALOGUE_METIER_PILOTE,
        details={
            "metier": resultat.metier,
            "nb_ajoutees": resultat.nb_ajoutees,
            "nb_deja_presentes": resultat.nb_deja_presentes,
        },
    )
    return ResultatCatalogueMetierBoOut(
        metier=resultat.metier,
        libelle=resultat.libelle,
        nb_ajoutees=resultat.nb_ajoutees,
        nb_deja_presentes=resultat.nb_deja_presentes,
    )


async def lister_pilotes(
    s: AsyncSession, *, statut: str | None, recherche: str | None
) -> list[PiloteResume]:
    depuis = datetime.now(UTC) - _FENETRE_ACTIVITE
    pilotes = await comptes.lister_pilotes(s, statut=statut, recherche=recherche)
    stats_devis = await devis.statistiques_devis(s, depuis)
    stats_dictees = await dictees.statistiques_dictees(s, depuis)
    resultat = []
    for p in pilotes:
        d = stats_devis.get(p.entreprise_id)
        q = stats_dictees.get(p.entreprise_id)
        resultat.append(
            PiloteResume(
                **_pilote_out(p).model_dump(),
                devis_30j=d.crees if d else 0,
                derniere_activite=_plus_recente(
                    d.dernier_devis_le if d else None, q.derniere_le if q else None
                ),
            )
        )
    return resultat


def _plus_recente(*dates: datetime | None) -> datetime | None:
    connues = [d for d in dates if d is not None]
    return max(connues) if connues else None


def _changement(ligne: RowMapping | None) -> ChangementAbonnement | None:
    if ligne is None:
        return None
    details: dict[str, Any] = ligne["details"] or {}
    return ChangementAbonnement(
        ancien_statut=str(details.get("ancien_statut", "")),
        nouveau_statut=str(details.get("nouveau_statut", "")),
        motif=details.get("motif"),
        par=ligne["nom_affiche"],
        le=ligne["horodatage"],
    )


async def detail_pilote(s: AsyncSession, entreprise_id: UUID) -> PiloteDetail:
    pilote = await comptes.lire_pilote(s, entreprise_id)
    if pilote is None:
        raise _introuvable()
    dernier = await repo.lire_journal(
        s, entreprise_id=entreprise_id, action=CHANGEMENT_ABONNEMENT, limite=1
    )
    abo_stripe = await abonnement_stripe.abonnement_pilote(s, entreprise_id)
    return PiloteDetail(
        **_pilote_out(pilote).model_dump(),
        nb_prestations=await catalogue.nombre_prestations(s, entreprise_id),
        dernier_changement_abonnement=_changement(dernier[0] if dernier else None),
        abonnement_stripe=(
            AbonnementStripeBoOut(
                statut=abo_stripe.statut,
                moyen_paiement=abo_stripe.moyen_paiement,
                essai_fin_le=abo_stripe.essai_fin_le,
                periode_courante_fin_le=abo_stripe.periode_courante_fin_le,
                stripe_lie=abo_stripe.stripe_lie,
            )
            if abo_stripe is not None
            else None
        ),
    )


# ---------------------------------------------------------------------------
# Abonnement (US-49)
# ---------------------------------------------------------------------------


async def changer_abonnement(
    s: AsyncSession, membre: Membre, entreprise_id: UUID, data: AbonnementUpdate
) -> AbonnementOut:
    """ACTIF <-> SUSPENDU. Suspendu : `valider_devis()` refuse toute validation (MPD) et
    m5 l'annonce à l'artisan ; ses données restent consultables."""
    try:
        ancien = await comptes.changer_abonnement(s, entreprise_id, data.statut)
    except comptes.EntrepriseIntrouvable:
        raise _introuvable() from None
    except comptes.AbonnementCloture:
        raise _http(
            status.HTTP_409_CONFLICT, "Compte clôturé : son abonnement ne peut plus changer"
        ) from None
    except comptes.AbonnementInchange:
        raise _http(
            status.HTTP_409_CONFLICT, f"L'abonnement est déjà {data.statut.lower()}"
        ) from None
    await repo.journaliser(
        s,
        membre_id=membre.id,
        entreprise_id=entreprise_id,
        action=CHANGEMENT_ABONNEMENT,
        details={"ancien_statut": ancien, "nouveau_statut": data.statut, "motif": data.motif},
    )
    return AbonnementOut(
        entreprise_id=entreprise_id, ancien_statut=ancien, statut_abonnement=data.statut
    )


# ---------------------------------------------------------------------------
# Journal
# ---------------------------------------------------------------------------


def entree_journal(ligne: RowMapping) -> EntreeJournal:
    return EntreeJournal(
        id=ligne["id"],
        entreprise_id=ligne["entreprise_id"],
        nom_commercial=ligne["nom_commercial"],
        acteur_type=ligne["acteur_type"],
        acteur=ligne["nom_affiche"],
        action=ligne["action"],
        details=ligne["details"],
        horodatage=ligne["horodatage"],
    )


# ---------------------------------------------------------------------------
# Métriques (US-48) : nombres et durées, jamais de contenu
# ---------------------------------------------------------------------------


def _ratio(numerateur: int, denominateur: int) -> Decimal | None:
    if denominateur <= 0:
        return None
    return (Decimal(numerateur) / Decimal(denominateur)).quantize(_CENTIEME, ROUND_HALF_UP)


def _mediane_minutes(secondes: Sequence[int]) -> Decimal | None:
    """Médiane exacte en Decimal (pas de float, cf. RG_03), en minutes au centième."""
    if not secondes:
        return None
    tri = sorted(secondes)
    milieu = len(tri) // 2
    if len(tri) % 2:
        valeur = Decimal(tri[milieu])
    else:
        valeur = (Decimal(tri[milieu - 1]) + Decimal(tri[milieu])) / 2
    return (valeur / 60).quantize(_CENTIEME, ROUND_HALF_UP)


async def _delais_par_entreprise(s: AsyncSession, depuis: datetime) -> dict[UUID, list[int]]:
    envois = await devis.envois_dictes(s, depuis)
    dates = await dictees.dates_des_dictees(s, [e.demande_id for e in envois])
    delais: dict[UUID, list[int]] = {}
    for e in envois:
        dictee_le = dates.get(e.demande_id)
        if dictee_le is not None:
            delais.setdefault(e.entreprise_id, []).append(
                (e.envoye_le - dictee_le) // timedelta(seconds=1)
            )
    return delais


async def metriques(s: AsyncSession, jours: int) -> Metriques:
    depuis = datetime.now(UTC) - timedelta(days=jours)
    comptes_stats = await comptes.statistiques_comptes(s)
    pilotes = await comptes.lister_pilotes(s, limite=10_000)
    stats_devis = await devis.statistiques_devis(s, depuis)
    stats_dictees = await dictees.statistiques_dictees(s, depuis)
    delais = await _delais_par_entreprise(s, depuis)
    lignes = []
    for p in pilotes:
        d = stats_devis.get(p.entreprise_id)
        q = stats_dictees.get(p.entreprise_id)
        lignes.append(
            MetriquesPilote(
                entreprise_id=p.entreprise_id,
                nom_commercial=p.nom_commercial,
                statut_abonnement=p.statut_abonnement,
                dictees_vocales=q.vocales if q else 0,
                dictees_ecrites=q.ecrites if q else 0,
                dictees_en_erreur=q.en_erreur if q else 0,
                taux_erreur_ia=_ratio(q.en_erreur, q.terminees) if q else None,
                devis_crees=d.crees if d else 0,
                devis_valides=d.valides if d else 0,
                devis_envoyes=d.envoyes if d else 0,
                devis_acceptes=d.acceptes if d else 0,
                devis_refuses=d.refuses if d else 0,
                corrections_par_devis_envoye=(
                    _ratio(d.versions_correctives, d.dossiers_envoyes) if d else None
                ),
                delai_median_dictee_envoi_minutes=_mediane_minutes(delais.get(p.entreprise_id, [])),
                derniere_activite=_plus_recente(
                    d.dernier_devis_le if d else None, q.derniere_le if q else None
                ),
            )
        )
    return Metriques(
        periode_jours=jours,
        depuis=depuis,
        entreprises_par_statut=comptes_stats.entreprises_par_statut,
        utilisateurs=comptes_stats.utilisateurs,
        pilotes=lignes,
    )


async def lister_signalements(
    s: AsyncSession, *, entreprise_id: UUID | None = None, limite: int = 50
) -> list[SignalementIAOut]:
    """Signalements d'erreur IA (US-12) : objet et commentaire, jamais de transcription."""
    signalements = await dictees.lister_signalements(s, entreprise_id=entreprise_id, limite=limite)
    if not signalements:
        return []
    noms = {
        p.entreprise_id: p.nom_commercial for p in await comptes.lister_pilotes(s, limite=10_000)
    }
    return [
        SignalementIAOut(
            id=sig.id,
            entreprise_id=sig.entreprise_id,
            nom_commercial=noms.get(sig.entreprise_id),
            demande_source_id=sig.demande_source_id,
            objet=sig.objet,
            commentaire=sig.commentaire,
            created_at=sig.created_at,
        )
        for sig in signalements
    ]


CONTACT_PILOTE = "CONTACT_PILOTE"


async def contacter_pilote(
    s: AsyncSession,
    membre: Membre,
    entreprise_id: UUID,
    data: ContacterPiloteRequest,
    sender: EmailSender,
) -> ContacterPiloteOut:
    """Envoie un e-mail au compte propriétaire du pilote depuis B01 (journalisé sans contenu)."""
    pilote = await comptes.lire_pilote(s, entreprise_id)
    if pilote is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pilote introuvable.")
    if pilote.statut_abonnement == "CLOTURE" or not pilote.contact_email:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ce pilote est clôturé ou sans adresse e-mail."
        )
    objet_propre = " ".join(data.objet.split())
    paragraphes = "".join(
        f"<p>{escape(p).replace(chr(10), '<br>')}</p>"
        for p in data.message.split("\n\n")
        if p.strip()
    )
    courriel = OutgoingEmail(
        to=pilote.contact_email,
        subject=objet_propre,
        text=f"{data.message}\n\n— L'équipe Rudder ({membre.nom_affiche})",
        html=(
            '<div style="font-family:Arial,sans-serif;color:#17243A;max-width:560px">'
            f"{paragraphes}"
            '<p style="color:#657588;font-size:13px">— L’équipe Rudder '
            f"({escape(membre.nom_affiche)})</p>"
            "</div>"
        ),
        from_name="Équipe Rudder",
    )
    try:
        await sender.send(courriel)
    except Exception:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "L'envoi de l'e-mail a échoué : réessayez."
        ) from None
    await repo.journaliser(
        s,
        membre_id=membre.id,
        entreprise_id=entreprise_id,
        action=CONTACT_PILOTE,
        details={"objet": objet_propre},
    )
    return ContacterPiloteOut(destinataire=pilote.contact_email, envoye_le=datetime.now(UTC))


async def lister_notifications(s: AsyncSession, membre: Membre) -> NotificationsBoListeOut:
    """Agrège les alertes d'administration (signalements IA, suspensions, invitations > 48 h)."""
    ligne_membre = await repo.membre_actif(s, membre.id)
    lues_le: datetime | None = (
        ligne_membre["notifications_lues_le"] if ligne_membre is not None else None
    )
    elements: list[NotificationBoOut] = []

    sigs = await dictees.lister_signalements(s, limite=20)
    pilotes = await comptes.lister_pilotes(s, limite=500)
    noms = {p.entreprise_id: (p.nom_commercial or "Pilote sans nom") for p in pilotes}

    for sig in sigs:
        elements.append(
            NotificationBoOut(
                id=f"sig-{sig.id}",
                type="SIGNALEMENT_IA",
                entreprise_id=sig.entreprise_id,
                titre=f"Signalement IA · {noms.get(sig.entreprise_id, 'Pilote')}",
                detail=sig.objet + (f" — {sig.commentaire}" if sig.commentaire else ""),
                horodatage=sig.created_at,
                lue=lues_le is not None and sig.created_at <= lues_le,
            )
        )

    seuil_invit = datetime.now(UTC) - timedelta(hours=48)
    for p in pilotes:
        if p.statut_abonnement == "SUSPENDU":
            elements.append(
                NotificationBoOut(
                    id=f"susp-{p.entreprise_id}",
                    type="PILOTE_SUSPENDU",
                    entreprise_id=p.entreprise_id,
                    titre=f"Abonnement suspendu · {p.nom_commercial or 'Pilote'}",
                    detail="La validation des devis est suspendue pour ce compte.",
                    horodatage=p.cree_le,
                    lue=lues_le is not None and p.cree_le <= lues_le,
                )
            )
        elif p.en_attente_activation and p.statut_abonnement == "ACTIF" and p.cree_le < seuil_invit:
            elements.append(
                NotificationBoOut(
                    id=f"inv-{p.entreprise_id}",
                    type="INVITATION_EN_ATTENTE",
                    entreprise_id=p.entreprise_id,
                    titre=f"Invitation en attente · {p.nom_commercial or 'Pilote'}",
                    detail="Compte créé depuis plus de 48 h et non encore activé.",
                    horodatage=p.cree_le,
                    lue=lues_le is not None and p.cree_le <= lues_le,
                )
            )

    elements.sort(key=lambda n: n.horodatage, reverse=True)
    elements = elements[:30]
    non_lues = sum(1 for n in elements if not n.lue)
    return NotificationsBoListeOut(non_lues=non_lues, notifications=elements)


async def marquer_notifications_lues(s: AsyncSession, membre: Membre) -> None:
    await repo.marquer_notifications_lues(s, membre.id)


async def lister_membres(s: AsyncSession) -> list[MembreEquipeDetailOut]:
    lignes = await repo.lister_membres(s)
    return [MembreEquipeDetailOut.model_validate(dict(lg)) for lg in lignes]


async def modifier_mon_profil(
    s: AsyncSession, membre: Membre, data: ProfilEquipeUpdate
) -> MembreOut:
    nouveau_hash: str | None = None
    if data.nouveau_mot_de_passe is not None:
        if not data.ancien_mot_de_passe:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Indiquez votre mot de passe actuel pour en changer.",
            )
        hash_actuel = await repo.lire_membre_password(s, membre.id)
        if not hash_actuel or not verify_password(data.ancien_mot_de_passe, hash_actuel):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Mot de passe actuel incorrect.")
        nouveau_hash = await hash_password(data.nouveau_mot_de_passe)

    maj = await repo.maj_membre_profil(
        s, membre.id, nom_affiche=data.nom_affiche, password_hash=nouveau_hash
    )
    if maj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membre introuvable.")
    return MembreOut(id=maj["id"], nom_affiche=maj["nom_affiche"])


async def desactiver_membre(s: AsyncSession, membre: Membre, cible_id: UUID) -> None:
    if cible_id == membre.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Vous ne pouvez pas désactiver votre propre compte."
        )
    if await repo.compter_membres_actifs(s) <= 1:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Impossible de désactiver le dernier membre actif."
        )
    if not await repo.desactiver_membre_par_id(s, cible_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membre introuvable ou déjà inactif.")
