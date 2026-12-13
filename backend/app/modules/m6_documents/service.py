"""Règles du module m6_documents : PDF figé (US-29), envoi (US-32), lien public, RGPD (US-44).

* Le PDF est généré une fois, juste après la validation (DEC-035), puis relu tel quel : sa clé
  S3 est posée par le contrat de m5 et figée à l'envoi par trg_devis_garde (RG_05). Un devis
  validé sans PDF (validé avant M6, stockage indisponible) le reçoit à la première demande.
* Envoyer = créer un lien public, tracer l'envoi, envoyer l'email s'il y a lieu, puis passer
  le devis en ENVOYE. Jamais automatique : chaque envoi est une action de l'artisan (RG_01).
* Le jeton public n'est montré qu'une fois ; seule son empreinte HMAC est stockée.
"""

import asyncio
import base64
import hashlib
import hmac
import logging
import re
import secrets
from dataclasses import dataclass, replace
from datetime import UTC, datetime, time, timedelta
from html import escape
from io import BytesIO
from typing import Final
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import MissingSettingError, get_settings
from app.core.database import DbRole, TenantContext, get_sessionmaker, tenant_transaction
from app.core.erreurs_sql import CHECK_VIOLATION, message_pg, sqlstate
from app.core.mail import EmailSender, OutgoingEmail, PieceJointe, send_safely
from app.core.security import generate_token, hash_ip
from app.core.sms import OutgoingSms, SmsSender
from app.core.storage import StorageError, deposer_objet, lire_objet
from app.modules.m1_auth import contrat as m1
from app.modules.m5_devis import contrat as m5
from app.modules.m6_documents import repository as repo
from app.modules.m6_documents.rendu import LogoIntegre, rendre_html, rendre_pdf
from app.modules.m6_documents.schemas import (
    CopieAccepteeIn,
    CopieAccepteeOut,
    DemandeOtpIn,
    DemandeOtpOut,
    DevisPublicInfoOut,
    EnvoiIn,
    EnvoiOut,
    EnvoiPrerempli,
    RelanceOut,
    RelancerIn,
    ReponseClientPubliqueIn,
    ReponseClientPubliqueOut,
    SignaturePreuveOut,
    SignerDevisIn,
)

logger = logging.getLogger(__name__)

FUSEAU_LEGAL: Final = ZoneInfo("Europe/Paris")
LIEN_MARGE_APRES_VALIDITE: Final = timedelta(days=30)
LIEN_DUREE_MINIMALE: Final = timedelta(days=7)
_JETON_PUBLIC: Final = re.compile(r"[A-Za-z0-9_-]{32,64}")
_INTROUVABLE: Final = "Devis introuvable ou pas encore validé."
_LIEN_INVALIDE: Final = "Ce lien n'est plus valide. Demandez le devis à l'entreprise."
_STOCKAGE_INDISPONIBLE: Final = "Stockage des documents indisponible : réessayez dans un instant."


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


# ---------------------------------------------------------------------------
# PDF figé (US-29)
# ---------------------------------------------------------------------------


def cle_pdf(entreprise_id: UUID, devis_id: UUID) -> str:
    """Dossier `pdfs/` cloisonné par entreprise ; la clé dérive du contexte tenant."""
    return f"{get_settings().S3_PREFIX_PDFS}{entreprise_id}/{devis_id}.pdf"


def nom_fichier(devis: m5.DevisFige) -> str:
    return f"Devis-{devis.numero}.pdf"


async def _logo(s: AsyncSession, devis: m5.DevisFige) -> LogoIntegre | None:
    """Logo figé dans le devis (clé du snapshot, RG_05), pas le logo actuel du profil."""
    entreprise = devis.snapshot.get("entreprise")
    cle = entreprise.get("logo_url") if isinstance(entreprise, dict) else None
    if not isinstance(cle, str) or not cle:
        return None
    logo = await m1.logo_entreprise(s, cle)
    return LogoIntegre(logo.contenu, logo.type_mime)


async def html_devis(s: AsyncSession, devis: m5.DevisFige) -> str:
    return rendre_html(devis, await _logo(s, devis))


async def _devis(s: AsyncSession, devis_id: UUID) -> m5.DevisFige:
    devis = await m5.devis_fige(s, devis_id)
    if devis is None:  # inexistant, d'une autre entreprise (RLS) ou brouillon : même réponse
        raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
    return devis


async def _assurer_pdf(s: AsyncSession, ctx: TenantContext, devis: m5.DevisFige) -> m5.DevisFige:
    """Génère, dépose et référence le PDF s'il manque (devis verrouillé par `devis_fige`)."""
    if devis.pdf_url:
        return devis
    pdf = await asyncio.to_thread(rendre_pdf, await html_devis(s, devis))
    cle = cle_pdf(ctx.entreprise_id, devis.id)
    await deposer_objet(cle, pdf, "application/pdf")
    if not await m5.enregistrer_pdf(s, devis.id, cle):
        raise RuntimeError(f"PDF du devis {devis.id} non référencé (statut {devis.statut})")
    return replace(devis, pdf_url=cle)


async def generer_apres_validation(s: AsyncSession, ctx: TenantContext, devis_id: UUID) -> None:
    """Appelé dans la transaction de validation. Un échec n'annule jamais la validation : le
    PDF sera produit à la première demande (`pdf_du_devis`). Point de sauvegarde : une erreur
    SQL ne laisse pas la transaction de validation inutilisable."""
    try:
        async with s.begin_nested():
            devis = await m5.devis_fige(s, devis_id)
            if devis is not None:
                await _assurer_pdf(s, ctx, devis)
    # Toute panne (stockage, police, gabarit) est rattrapée plus tard ; elle est journalisée
    # avec sa trace, mais ne doit pas faire perdre le numéro que l'artisan vient d'obtenir.
    except Exception:
        logger.exception(
            "PDF non généré à la validation du devis %s (rattrapage différé)", devis_id
        )


async def pdf_du_devis(s: AsyncSession, ctx: TenantContext, devis_id: UUID) -> tuple[str, bytes]:
    """Nom de fichier et octets du PDF figé (généré d'abord s'il manque)."""
    devis = await _devis(s, devis_id)
    try:
        devis = await _assurer_pdf(s, ctx, devis)
        if devis.pdf_url is None:  # garanti par _assurer_pdf ; garde pour le typage
            raise RuntimeError("PDF absent après génération")
        return nom_fichier(devis), await lire_objet(devis.pdf_url)
    except (StorageError, MissingSettingError):
        logger.exception("PDF du devis %s indisponible", devis_id)
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None


async def apercu_html(s: AsyncSession, devis_id: UUID) -> str:
    """E12 : même gabarit que le PDF, sans le générer."""
    devis = await _devis(s, devis_id)
    try:
        return await html_devis(s, devis)
    except (StorageError, MissingSettingError):
        logger.exception("Logo du devis %s illisible pour l'aperçu", devis_id)
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None


# ---------------------------------------------------------------------------
# Envoi et lien public (US-32, US-44)
# ---------------------------------------------------------------------------


def empreinte_jeton(jeton: str) -> str:
    """HMAC-SHA256 du jeton public avec `PUBLIC_LINK_TOKEN_PEPPER` (64 hex = char(64))."""
    pepper = get_settings().PUBLIC_LINK_TOKEN_PEPPER
    if pepper is None or not pepper.get_secret_value():
        raise MissingSettingError("PUBLIC_LINK_TOKEN_PEPPER n'est pas défini")
    cle = pepper.get_secret_value().encode()
    return hmac.new(cle, jeton.encode(), hashlib.sha256).hexdigest()


def lien_public(jeton: str) -> str:
    """Page de la PWA où le client lit, signe ou refuse le devis (US-32, US-38, DEC-076)."""
    base = get_settings().FRONTEND_URL
    if not base:
        raise MissingSettingError("FRONTEND_URL n'est pas défini : lien public impossible")
    return f"{base.rstrip('/')}/public/devis/{jeton}"


def expiration_lien(devis: m5.DevisFige, maintenant: datetime) -> datetime:
    """Fin de validité du devis (fin de journée, heure de Paris) + 30 jours ; 7 jours au
    moins pour un devis renvoyé tardivement."""
    fin_validite = datetime.combine(devis.date_validite, time.max, tzinfo=FUSEAU_LEGAL)
    return max(fin_validite + LIEN_MARGE_APRES_VALIDITE, maintenant + LIEN_DUREE_MINIMALE)


def _une_ligne(texte: str) -> str:
    """Valeur d'en-tête d'email : aucun retour à la ligne (injection d'en-têtes)."""
    return " ".join(texte.split())


@dataclass(frozen=True, slots=True)
class _Entreprise:
    nom: str
    email: str | None


def _entreprise(devis: m5.DevisFige) -> _Entreprise:
    e = devis.snapshot.get("entreprise")
    nom = e.get("nom_commercial") if isinstance(e, dict) else None
    email = e.get("email_contact") if isinstance(e, dict) else None
    return _Entreprise(
        nom=_une_ligne(nom) if isinstance(nom, str) and nom.strip() else "Votre artisan",
        email=email if isinstance(email, str) and email else None,
    )


def information_rgpd(entreprise: _Entreprise) -> str:
    """Mention US-44, codée en dur (RG_07) ; texte provisoire à faire valider (AVANCEMENT)."""
    contact = entreprise.email or "l'adresse indiquée sur le devis"
    return (
        f"Information sur vos données personnelles : {entreprise.nom} traite vos coordonnées "
        "et les informations du chantier pour établir et suivre ce devis. Données hébergées "
        "dans l'Union européenne et conservées selon les obligations légales. Pour exercer "
        "vos droits d'accès, de rectification, d'effacement et d'opposition : "
        f"{contact}. Réclamation possible auprès de la CNIL."
    )


def objet_par_defaut(devis: m5.DevisFige, entreprise: _Entreprise) -> str:
    sujet = f" {devis.objet}" if devis.objet else ""
    return f"Votre devis{sujet} — {entreprise.nom}"


def message_par_defaut(devis: m5.DevisFige, entreprise: _Entreprise) -> str:
    return (
        f"Bonjour,\n\nVeuillez trouver ci-joint notre devis {devis.numero}. "
        f"Je reste disponible pour toute question.\n\n{entreprise.nom}"
    )


def courriel_devis(
    devis: m5.DevisFige, destinataire: str, objet: str, message: str, lien: str, pdf: bytes
) -> OutgoingEmail:
    entreprise = _entreprise(devis)
    rgpd = information_rgpd(entreprise)
    paragraphes = "".join(
        f"<p>{escape(p).replace(chr(10), '<br>')}</p>" for p in message.split("\n\n") if p.strip()
    )
    html = (
        '<div style="font-family:Arial,sans-serif;color:#17243A;max-width:560px">'
        f"{paragraphes}"
        f'<p><a href="{escape(lien, quote=True)}" style="background:#43BFA2;color:#17243A;'
        'padding:12px 20px;border-radius:8px;text-decoration:none;font-weight:bold">'
        f"Consulter et signer le devis {escape(devis.numero)}</a></p>"
        '<p style="color:#657588;font-size:13px">Le devis est aussi joint à cet email (PDF). '
        f"Si le bouton ne fonctionne pas, copiez ce lien : {escape(lien)}</p>"
        '<hr style="border:none;border-top:1px solid #E2E8F0">'
        f'<p style="color:#657588;font-size:12px">{escape(rgpd)}</p></div>'
    )
    texte = (
        f"{message}\n\nConsulter et signer le devis {devis.numero} : {lien}\n"
        "(le devis est aussi joint à cet email)\n\n---\n"
        f"{rgpd}\n"
    )
    return OutgoingEmail(
        to=destinataire,
        subject=_une_ligne(objet),
        text=texte,
        html=html,
        pieces_jointes=(PieceJointe(nom_fichier(devis), pdf, "application/pdf"),),
        reply_to=entreprise.email,
        from_name=f"{entreprise.nom} via Rudder",
    )


def envoyable(devis: m5.DevisFige) -> bool:
    return not devis.archive and devis.statut in ("VALIDE", "ENVOYE")


async def envoi_prerempli(s: AsyncSession, devis_id: UUID) -> EnvoiPrerempli:
    """E13 : destinataire, objet et message par défaut (même texte que l'envoi sans saisie)."""
    devis = await _devis(s, devis_id)
    entreprise = _entreprise(devis)
    client = devis.snapshot.get("client")
    email = client.get("email") if isinstance(client, dict) else None
    return EnvoiPrerempli(
        destinataire=email if isinstance(email, str) and email else None,
        objet=objet_par_defaut(devis, entreprise),
        message=message_par_defaut(devis, entreprise),
        nom_fichier=nom_fichier(devis),
        envoyable=envoyable(devis),
    )


@dataclass(frozen=True, slots=True)
class ResultatEnvoi:
    envoi: EnvoiOut | None
    echec: str | None  # message pour l'artisan quand l'email n'est pas parti (502)


async def envoyer(
    s: AsyncSession, ctx: TenantContext, devis_id: UUID, data: EnvoiIn, sender: EmailSender
) -> ResultatEnvoi:
    if data.canal == "EMAIL" and data.destinataire is None:
        raise _http(422, "Indiquez l'adresse email du client.")
    devis = await _devis(s, devis_id)
    if devis.archive:
        raise _http(status.HTTP_409_CONFLICT, "Ce devis est archivé : il ne s'envoie plus.")
    if not envoyable(devis):
        raise _http(status.HTTP_409_CONFLICT, "Ce devis a déjà reçu la réponse du client.")
    try:
        devis = await _assurer_pdf(s, ctx, devis)
        if devis.pdf_url is None:  # garanti par _assurer_pdf ; garde pour le typage
            raise RuntimeError("PDF absent après génération")
        pdf = await lire_objet(devis.pdf_url) if data.canal == "EMAIL" else b""
        jeton = generate_token()
        lien = lien_public(jeton)
        empreinte = empreinte_jeton(jeton)
    except (StorageError, MissingSettingError):
        logger.exception("Envoi du devis %s impossible (stockage ou configuration)", devis_id)
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None

    maintenant = datetime.now(UTC)
    expire_le = expiration_lien(devis, maintenant)
    lien_id = await repo.creer_lien(s, devis.id, ctx.utilisateur_id, empreinte, expire_le)
    client = devis.snapshot.get("client")
    nom_client = client.get("nom_ou_raison_sociale") if isinstance(client, dict) else None
    destinataire = str(data.destinataire) if data.destinataire else (nom_client or "Client")
    envoi_id = await repo.tracer_envoi(s, devis.id, ctx.utilisateur_id, data.canal, destinataire)

    if data.canal == "EMAIL":
        entreprise = _entreprise(devis)
        courriel = courriel_devis(
            devis,
            destinataire,
            data.objet or objet_par_defaut(devis, entreprise),
            data.message or message_par_defaut(devis, entreprise),
            lien,
            pdf,
        )
        try:
            await sender.send(courriel)
        # Toute panne du relais (réseau, refus, configuration) devient un envoi ECHEC tracé :
        # la transaction est validée, le lien inutilisé est révoqué, le devis reste VALIDE.
        except Exception as exc:
            logger.exception("Échec de l'envoi par email du devis %s", devis_id)
            await repo.marquer_echec(s, envoi_id, type(exc).__name__)
            await repo.revoquer_lien(s, lien_id)
            return ResultatEnvoi(
                None, "L'email n'est pas parti : vérifiez l'adresse puis réessayez."
            )

    await m5.marquer_envoye(s, devis.id)
    return ResultatEnvoi(
        EnvoiOut(
            canal=data.canal,
            destinataire=destinataire,
            lien=lien,
            lien_expire_le=expire_le,
            statut_devis="ENVOYE",
        ),
        None,
    )


async def consulter_public(s: AsyncSession, jeton: str) -> tuple[str, bytes]:
    """Lien public (rôle auth_user) : nom de fichier et PDF figé, rien d'autre."""
    if not _JETON_PUBLIC.fullmatch(jeton):
        raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
    try:
        lien = await repo.consulter_lien(s, empreinte_jeton(jeton))
        if lien is None or not lien["pdf_url"]:
            raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
        return f"Devis-{lien['numero_devis']}.pdf", await lire_objet(lien["pdf_url"])
    except (StorageError, MissingSettingError):
        logger.exception("Consultation d'un lien public impossible")
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None


async def info_public(s: AsyncSession, jeton: str) -> DevisPublicInfoOut:
    """Métadonnées minimales d'un devis depuis son lien public (US-32, auth_user)."""
    if not _JETON_PUBLIC.fullmatch(jeton):
        raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
    try:
        ligne = await repo.info_lien(s, empreinte_jeton(jeton))
    except MissingSettingError:
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
    return DevisPublicInfoOut.model_validate(dict(ligne))


async def repondre_public(
    s: AsyncSession, jeton: str, data: ReponseClientPubliqueIn
) -> ReponseClientPubliqueOut:
    """Réponse du client final (ACCEPTE / REFUSE + motif) depuis le lien public (US-32)."""
    if not _JETON_PUBLIC.fullmatch(jeton):
        raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
    try:
        ligne = await repo.repondre_lien(s, empreinte_jeton(jeton), data.decision, data.motif)
    except MissingSettingError:
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None
    except DBAPIError as exc:
        if sqlstate(exc) == CHECK_VIOLATION:
            raise _http(status.HTTP_409_CONFLICT, message_pg(exc)) from None
        raise
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
    return ReponseClientPubliqueOut.model_validate(dict(ligne))


async def envoyer_copie_acceptee(
    s: AsyncSession,
    ctx: TenantContext,
    devis_id: UUID,
    data: CopieAccepteeIn,
    sender: EmailSender,
) -> CopieAccepteeOut:
    """E15 : envoie par e-mail au client la copie PDF confirmée d'un devis accepté."""
    devis = await _devis(s, devis_id)
    if devis.archive or devis.statut != "ACCEPTE":
        raise _http(
            status.HTTP_409_CONFLICT,
            "Seul un devis accepté (non archivé) peut recevoir une copie confirmée.",
        )
    client = devis.snapshot.get("client")
    email_defaut = client.get("email") if isinstance(client, dict) else None
    destinataire = (
        str(data.destinataire)
        if data.destinataire
        else (email_defaut if isinstance(email_defaut, str) and email_defaut else None)
    )
    if not destinataire:
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Indiquez l'adresse e-mail du client pour envoyer la copie confirmée.",
        )
    _, pdf = await pdf_du_devis(s, ctx, devis_id)
    entreprise = _entreprise(devis)
    rgpd = information_rgpd(entreprise)
    maintenant = datetime.now(UTC)
    date_txt = maintenant.astimezone(FUSEAU_LEGAL).strftime("%d/%m/%Y à %H:%M")
    objet = _une_ligne(f"Confirmation d'acceptation — Devis {devis.numero} ({entreprise.nom})")
    corps_txt = (
        f"Bonjour,\n\nNous vous confirmons l'acceptation du devis {devis.numero} "
        f"(confirmé le {date_txt}).\nVous trouverez une copie du devis au format PDF en pièce "
        f"jointe.\n\nCordialement,\n{entreprise.nom}\n\n---\n{rgpd}\n"
    )
    corps_html = (
        '<div style="font-family:Arial,sans-serif;color:#17243A;max-width:560px">'
        f"<p>Bonjour,</p><p>Nous vous confirmons l'acceptation du devis "
        f"<strong>{escape(devis.numero)}</strong> (copie confirmée le {escape(date_txt)}).</p>"
        "<p>Vous trouverez le devis au format PDF en pièce jointe.</p>"
        f"<p>Cordialement,<br>{escape(entreprise.nom)}</p>"
        '<hr style="border:none;border-top:1px solid #E2E8F0">'
        f'<p style="color:#657588;font-size:12px">{escape(rgpd)}</p></div>'
    )
    envoi_id = await repo.tracer_envoi(s, devis.id, ctx.utilisateur_id, "EMAIL", destinataire)
    courriel = OutgoingEmail(
        to=destinataire,
        subject=objet,
        text=corps_txt,
        html=corps_html,
        pieces_jointes=(PieceJointe(nom_fichier(devis), pdf, "application/pdf"),),
        reply_to=entreprise.email,
        from_name=f"{entreprise.nom} via Rudder",
    )
    try:
        await sender.send(courriel)
    except Exception as exc:
        logger.exception("Échec de l'envoi de la copie confirmée du devis %s", devis_id)
        await repo.marquer_echec(s, envoi_id, type(exc).__name__)
        raise _http(
            status.HTTP_502_BAD_GATEWAY,
            "L'e-mail n'est pas parti : vérifiez l'adresse puis réessayez.",
        ) from None
    return CopieAccepteeOut(destinataire=destinataire, envoye_le=maintenant)


# ---------------------------------------------------------------------------
# US-38 : Signature électronique simple (SES eIDAS) + OTP Email / SMS
# ---------------------------------------------------------------------------

_SIGNATURE_PNG_MAX_OCTETS = 300 * 1024
_MENTION_ACCORD_DEFAUT = "Bon pour accord — Devis accepté et signé électroniquement."


def _verifier_signature_png(data_url: str) -> None:
    prefixe = "data:image/png;base64,"
    if not data_url.startswith(prefixe):
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "La signature doit être une image PNG valide (data URL).",
        )
    try:
        brut = base64.b64decode(data_url[len(prefixe) :], validate=True)
    except Exception:
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Signature PNG corrompue."
        ) from None
    if len(brut) == 0 or len(brut) > _SIGNATURE_PNG_MAX_OCTETS:
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "La signature dépasse la taille maximale autorisée (300 Ko).",
        )
    try:
        with Image.open(BytesIO(brut)) as img:
            img.verify()
            if img.format != "PNG":
                raise ValueError("Format non PNG")
    except (UnidentifiedImageError, OSError, ValueError):
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Image de signature PNG invalide."
        ) from None


async def demander_otp_signature(
    s: AsyncSession,
    jeton: str,
    data: DemandeOtpIn,
    email_sender: EmailSender,
    sms_sender: SmsSender,
) -> DemandeOtpOut:
    """Envoie un code OTP à 6 chiffres par Email ou SMS pour valider la signature eIDAS."""
    if not _JETON_PUBLIC.fullmatch(jeton):
        raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
    code = f"{secrets.randbelow(1_000_000):06d}"
    expire_le = datetime.now(UTC) + timedelta(minutes=10)
    try:
        row = await repo.creer_otp_signature(
            s, empreinte_jeton(jeton), data.canal, empreinte_jeton(code), expire_le
        )
    except MissingSettingError:
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None
    except DBAPIError as exc:
        if sqlstate(exc) == CHECK_VIOLATION:
            msg = message_pg(exc)
            if "déjà reçu" in msg:
                code_http = status.HTTP_409_CONFLICT
            elif "Trop de codes" in msg:
                code_http = status.HTTP_429_TOO_MANY_REQUESTS
            else:
                code_http = status.HTTP_422_UNPROCESSABLE_CONTENT
            raise _http(code_http, msg) from None
        raise
    if row is None:
        raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)

    destinataire = str(row["destinataire_reel"])
    numero = str(row["numero_devis"] or "")
    nom_ent = str(row["entreprise_nom"] or "Rudder")

    if data.canal == "EMAIL":
        courriel = OutgoingEmail(
            to=destinataire,
            subject=_une_ligne(f"Code de signature ({code}) — Devis {numero}"),
            text=(
                f"Votre code de vérification pour signer électroniquement le devis {numero} "
                f"({nom_ent}) est : {code}\n\nValable 10 minutes."
            ),
            html=(
                '<div style="font-family:Arial,sans-serif;color:#17243A;max-width:520px">'
                f"<p>Votre code de vérification pour signer le devis "
                f"<strong>{escape(numero)}</strong> ({escape(nom_ent)}) :</p>"
                f'<p style="font-size:28px;font-weight:800;letter-spacing:4px">{code}</p>'
                '<p style="color:#657588;font-size:13px">Ce code expire dans 10 minutes.</p></div>'
            ),
        )
        try:
            await email_sender.send(courriel)
        except Exception:
            logger.exception("Échec envoi OTP email pour devis %s", numero)
            raise _http(
                status.HTTP_502_BAD_GATEWAY, "Envoi du code par email impossible."
            ) from None
    else:
        sms = OutgoingSms(
            to=destinataire,
            message=(
                f"Rudder / {nom_ent} : votre code de signature devis {numero} "
                f"est {code} (10 min)."
            ),
        )
        try:
            await sms_sender.send(sms)
        except MissingSettingError:
            raise _http(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Envoi par SMS indisponible : choisissez le code par e-mail.",
            ) from None
        except Exception:
            logger.exception("Échec envoi OTP SMS pour devis %s", numero)
            raise _http(status.HTTP_502_BAD_GATEWAY, "Envoi du code SMS impossible.") from None

    settings = get_settings()
    code_dev = (
        code
        if settings.APP_ENV == "development"
        and data.canal == "SMS"
        and settings.SMS_PROVIDER.strip().lower() == "simulateur"
        else None
    )
    return DemandeOtpOut(
        canal=data.canal,
        destinataire_masque=str(row["destinataire_masque"]),
        expire_le=expire_le,
        code_dev=code_dev,
    )


def cle_pdf_signe(entreprise_id: UUID, devis_id: UUID) -> str:
    return f"{get_settings().S3_PREFIX_PDFS}{entreprise_id}/{devis_id}_signe.pdf"


async def signer_devis_public(
    jeton: str,
    data: SignerDevisIn,
    *,
    ip: str | None,
    user_agent: str | None,
    email_sender: EmailSender,
) -> SignaturePreuveOut:
    """Valide le code OTP, enregistre la signature SES eIDAS et génère le PDF signé."""
    if not _JETON_PUBLIC.fullmatch(jeton):
        raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
    _verifier_signature_png(data.signature_png_data_url)

    token_hash = empreinte_jeton(jeton)
    ip_h = hash_ip(ip) or hashlib.sha256(b"ip-inconnue").hexdigest()
    ua_clean = user_agent[:255] if user_agent else None
    auth_sm = get_sessionmaker(DbRole.AUTH)

    async with auth_sm() as s1, s1.begin():
        try:
            lien = await repo.consulter_lien(s1, token_hash)
            if lien is None or not lien["pdf_url"]:
                raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
            pdf_original = await lire_objet(lien["pdf_url"])
        except (StorageError, MissingSettingError):
            raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None

        hash_orig = hashlib.sha256(pdf_original).hexdigest()
        try:
            sig = await repo.valider_otp_et_signer(
                s1,
                token_hash=token_hash,
                code_hash=empreinte_jeton(data.code_otp),
                signataire_nom=data.signataire_nom,
                signature_png_b64=data.signature_png_data_url,
                hash_pdf_original=hash_orig,
                ip_hash=ip_h,
                user_agent=ua_clean,
                mention_accord=_MENTION_ACCORD_DEFAUT,
            )
        except DBAPIError as exc:
            if sqlstate(exc) == CHECK_VIOLATION:
                msg = message_pg(exc)
                code_http = (
                    status.HTTP_409_CONFLICT
                    if "déjà reçu" in msg
                    else status.HTTP_400_BAD_REQUEST
                )
                raise _http(code_http, msg) from None
            raise
        if sig is None:
            raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)

    if sig["signature_id"] is None:
        # Levée hors de la transaction : l'essai raté reste compté (DEC-071).
        raise _http(status.HTTP_400_BAD_REQUEST, "Code de vérification incorrect.")

    entreprise_id = UUID(str(sig["entreprise_id"]))
    devis_id = UUID(str(sig["devis_id"]))
    signe_le = sig["signe_le"]
    signe_le_fr = signe_le.astimezone(FUSEAU_LEGAL).strftime("%d/%m/%Y à %H:%M")

    certificat = {
        "signataire_nom": data.signataire_nom,
        "signe_le_fr": signe_le_fr,
        "canal_otp": sig["canal_otp"],
        "hash_pdf_original": hash_orig,
        "ip_hash": ip_h,
        "mention_accord": _MENTION_ACCORD_DEFAUT,
        "signature_png_data_url": data.signature_png_data_url,
    }
    cle_signe = cle_pdf_signe(entreprise_id, devis_id)
    async with tenant_transaction(entreprise_id) as ts:
        devis_fige = await m5.devis_fige(ts, devis_id)
        if devis_fige is None:
            raise RuntimeError("Devis signé introuvable")
        logo = await _logo(ts, devis_fige)
        html_signe = rendre_html(devis_fige, logo, signature_certificat=certificat)
        pdf_signe = await asyncio.to_thread(rendre_pdf, html_signe)

    hash_signe = hashlib.sha256(pdf_signe).hexdigest()
    await deposer_objet(cle_signe, pdf_signe, "application/pdf")
    async with auth_sm() as s2, s2.begin():
        await repo.enregistrer_pdf_signe_public(s2, token_hash, cle_signe, hash_signe)

    numero = str(sig["numero_devis"] or devis_id)
    nom_ent = str(sig["entreprise_nom"] or "Rudder")
    piece = PieceJointe(f"Devis-{numero}-signe.pdf", pdf_signe, "application/pdf")
    for dest in {sig["client_email"], sig["entreprise_email"]}:
        if isinstance(dest, str) and dest.strip():
            await send_safely(
                email_sender,
                OutgoingEmail(
                    to=dest,
                    subject=_une_ligne(f"Devis {numero} signé électroniquement — {nom_ent}"),
                    text=(
                        f"Le devis {numero} a été signé électroniquement par "
                        f"{data.signataire_nom} le {signe_le_fr}.\n"
                        "Vous trouverez la version signée avec certificat eIDAS "
                        "en pièce jointe."
                    ),
                    html=(
                        '<div style="font-family:Arial,sans-serif;color:#17243A;max-width:540px">'
                        f"<p>Le devis <strong>{escape(numero)}</strong> a été signé "
                        f"électroniquement par <strong>{escape(data.signataire_nom)}</strong> "
                        f"le {escape(signe_le_fr)}.</p>"
                        "<p>Vous trouverez le PDF signé avec certificat eIDAS en pièce jointe.</p>"
                        "</div>"
                    ),
                    pieces_jointes=(piece,),
                ),
            )

    return SignaturePreuveOut(
        id=UUID(str(sig["signature_id"])),
        devis_id=devis_id,
        signataire_nom=data.signataire_nom,
        signataire_email=sig["client_email"],
        signataire_telephone=None,
        canal_otp="SMS" if sig["canal_otp"] == "SMS" else "EMAIL",
        otp_verifie_le=sig["otp_verifie_le"],
        hash_pdf_original=hash_orig,
        hash_pdf_signe=hash_signe,
        pdf_signe_disponible=True,
        mention_accord=_MENTION_ACCORD_DEFAUT,
        signe_le=signe_le,
    )


async def consulter_pdf_signe_public(s: AsyncSession, jeton: str) -> tuple[str, bytes]:
    if not _JETON_PUBLIC.fullmatch(jeton):
        raise _http(status.HTTP_404_NOT_FOUND, _LIEN_INVALIDE)
    try:
        row = await repo.consulter_pdf_signe_public(s, empreinte_jeton(jeton))
        if row is None or not row["pdf_signe_url"]:
            raise _http(status.HTTP_404_NOT_FOUND, "Document signé indisponible.")
        return f"Devis-{row['numero_devis']}-signe.pdf", await lire_objet(row["pdf_signe_url"])
    except (StorageError, MissingSettingError):
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None


async def lire_signature_artisan(s: AsyncSession, devis_id: UUID) -> SignaturePreuveOut:
    await _devis(s, devis_id)
    row = await repo.lire_signature_devis(s, devis_id)
    if row is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Aucune signature électronique pour ce devis.")
    return SignaturePreuveOut(
        id=UUID(str(row["id"])),
        devis_id=UUID(str(row["devis_id"])),
        signataire_nom=str(row["signataire_nom"]),
        signataire_email=row["signataire_email"],
        signataire_telephone=row["signataire_telephone"],
        canal_otp="SMS" if row["canal_otp"] == "SMS" else "EMAIL",
        otp_verifie_le=row["otp_verifie_le"],
        hash_pdf_original=str(row["hash_pdf_original"]),
        hash_pdf_signe=row["hash_pdf_signe"],
        pdf_signe_disponible=bool(row["pdf_signe_url"]),
        mention_accord=str(row["mention_accord"]),
        signe_le=row["signe_le"],
    )


async def pdf_signe_artisan(s: AsyncSession, devis_id: UUID) -> tuple[str, bytes]:
    devis = await _devis(s, devis_id)
    row = await repo.lire_signature_devis(s, devis_id)
    if row is None or not row["pdf_signe_url"]:
        raise _http(status.HTTP_404_NOT_FOUND, "PDF signé introuvable pour ce devis.")
    try:
        return f"Devis-{devis.numero}-signe.pdf", await lire_objet(str(row["pdf_signe_url"]))
    except (StorageError, MissingSettingError):
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None


# ---------------------------------------------------------------------------
# US-37 : Relances manuelles et automatiques
# ---------------------------------------------------------------------------


async def lister_relances_devis(s: AsyncSession, devis_id: UUID) -> list[RelanceOut]:
    await _devis(s, devis_id)
    return [RelanceOut.model_validate(dict(r)) for r in await repo.lister_relances(s, devis_id)]


async def _executer_relance(
    s: AsyncSession,
    *,
    ctx: TenantContext,
    devis: m5.DevisFige,
    numero_relance: int,
    declenchee_par: str,
    message_personnalise: str | None,
    sender: EmailSender,
) -> RelanceOut:
    client = devis.snapshot.get("client")
    destinataire = client.get("email") if isinstance(client, dict) else None
    if not isinstance(destinataire, str) or not destinataire.strip():
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Adresse email du client requise pour envoyer une relance.",
        )
    devis = await _assurer_pdf(s, ctx, devis)
    if devis.pdf_url is None:
        raise RuntimeError("PDF absent après génération")
    pdf = await lire_objet(devis.pdf_url)
    jeton = generate_token()
    lien = lien_public(jeton)
    expire_le = expiration_lien(devis, datetime.now(UTC))
    lien_id = await repo.creer_lien(
        s, devis.id, ctx.utilisateur_id, empreinte_jeton(jeton), expire_le
    )
    entreprise = _entreprise(devis)
    msg_defaut = await repo.lire_message_relance_entreprise(s)
    corps = (
        message_personnalise
        or msg_defaut
        or (
            f"Bonjour,\n\nNous revenons vers vous concernant notre devis {devis.numero}. "
            f"Vous pouvez le consulter et le signer en ligne via le lien ci-dessous.\n\n"
            f"Je reste à votre disposition.\n\n{entreprise.nom}"
        )
    )
    objet = _une_ligne(f"Relance — Votre devis {devis.numero} ({entreprise.nom})")
    relance_id = await repo.inserer_relance(
        s,
        devis_id=devis.id,
        numero_relance=numero_relance,
        destinataire_email=destinataire,
        statut="PLANIFIEE",
        declenchee_par=declenchee_par,
        message_personnalise=message_personnalise,
    )
    courriel = courriel_devis(devis, destinataire, objet, corps, lien, pdf)
    try:
        await sender.send(courriel)
    except Exception as exc:
        logger.exception("Échec de l'envoi de la relance du devis %s", devis.id)
        await repo.revoquer_lien(s, lien_id)
        row = await repo.maj_relance(s, relance_id, statut="ECHEC", erreur=type(exc).__name__)
        return RelanceOut.model_validate(dict(row))
    row = await repo.maj_relance(s, relance_id, statut="ENVOYEE")
    return RelanceOut.model_validate(dict(row))


async def relancer_manuel(
    s: AsyncSession,
    ctx: TenantContext,
    devis_id: UUID,
    data: RelancerIn,
    sender: EmailSender,
) -> RelanceOut:
    devis = await _devis(s, devis_id)
    if devis.archive or devis.statut != "ENVOYE":
        raise _http(
            status.HTTP_409_CONFLICT,
            "Seul un devis envoyé (non archivé) en attente de réponse peut être relancé.",
        )
    num = (await repo.compter_relances_actives(s, devis_id)) + 1
    relance = await _executer_relance(
        s,
        ctx=ctx,
        devis=devis,
        numero_relance=num,
        declenchee_par="MANUEL",
        message_personnalise=data.message,
        sender=sender,
    )
    if relance.statut == "ECHEC":
        raise _http(
            status.HTTP_502_BAD_GATEWAY,
            "L'e-mail de relance n'est pas parti : vérifiez l'adresse puis réessayez.",
        )
    return relance


async def envoyer_relance_auto(
    s: AsyncSession,
    entreprise_id: UUID,
    devis_id: UUID,
    numero_relance: int,
    sender: EmailSender,
) -> bool:
    """Contrat pour m8_jobs.relances : envoie une relance automatique si toujours due."""
    devis = await m5.devis_fige(s, devis_id)
    if devis is None or devis.archive or devis.statut != "ENVOYE":
        return False
    system_ctx = TenantContext(
        utilisateur_id=entreprise_id, entreprise_id=entreprise_id, role="SYSTEME"
    )
    # Note : lien_partage_devis.cree_par_utilisateur_id référence utilisateur(id, entreprise_id).
    # On récupère le propriétaire actif de l'entreprise pour satisfaire la FK.
    from sqlalchemy import text

    uid = (
        await s.execute(
            text(
                "SELECT id FROM utilisateur WHERE entreprise_id = :eid AND supprime_le IS NULL "
                "ORDER BY (role = 'PROPRIETAIRE') DESC, created_at ASC LIMIT 1"
            ),
            {"eid": entreprise_id},
        )
    ).scalar_one_or_none()
    if uid is None:
        return False
    ctx = TenantContext(utilisateur_id=UUID(str(uid)), entreprise_id=entreprise_id, role="SYSTEME")
    _ = system_ctx
    relance = await _executer_relance(
        s,
        ctx=ctx,
        devis=devis,
        numero_relance=numero_relance,
        declenchee_par="AUTO",
        message_personnalise=None,
        sender=sender,
    )
    return relance.statut == "ENVOYEE"
