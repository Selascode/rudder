"""Règles du module m6_documents : PDF figé (US-29), envoi (US-32), lien public, RGPD (US-44).

* Le PDF est généré une fois, juste après la validation (DEC-035), puis relu tel quel : sa clé
  S3 est posée par le contrat de m5 et figée à l'envoi par trg_devis_garde (RG_05). Un devis
  validé sans PDF (validé avant M6, stockage indisponible) le reçoit à la première demande.
* Envoyer = créer un lien public, tracer l'envoi, envoyer l'email s'il y a lieu, puis passer
  le devis en ENVOYE. Jamais automatique : chaque envoi est une action de l'artisan (RG_01).
* Le jeton public n'est montré qu'une fois ; seule son empreinte HMAC est stockée.
"""

import asyncio
import hashlib
import hmac
import logging
import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime, time, timedelta
from html import escape
from typing import Final
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import MissingSettingError, get_settings
from app.core.database import TenantContext
from app.core.erreurs_sql import CHECK_VIOLATION, message_pg, sqlstate
from app.core.mail import EmailSender, OutgoingEmail, PieceJointe
from app.core.security import generate_token
from app.core.storage import StorageError, deposer_objet, lire_objet
from app.modules.m1_auth import contrat as m1
from app.modules.m5_devis import contrat as m5
from app.modules.m6_documents import repository as repo
from app.modules.m6_documents.rendu import LogoIntegre, rendre_html, rendre_pdf
from app.modules.m6_documents.schemas import (
    CopieAccepteeIn,
    CopieAccepteeOut,
    DevisPublicInfoOut,
    EnvoiIn,
    EnvoiOut,
    EnvoiPrerempli,
    ReponseClientPubliqueIn,
    ReponseClientPubliqueOut,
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
    base = get_settings().API_BASE_URL
    if not base:
        raise MissingSettingError("API_BASE_URL n'est pas défini : lien public impossible")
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
        f"Consulter le devis {escape(devis.numero)}</a></p>"
        '<p style="color:#657588;font-size:13px">Le devis est aussi joint à cet email (PDF). '
        f"Si le bouton ne fonctionne pas, copiez ce lien : {escape(lien)}</p>"
        '<hr style="border:none;border-top:1px solid #E2E8F0">'
        f'<p style="color:#657588;font-size:12px">{escape(rgpd)}</p></div>'
    )
    texte = (
        f"{message}\n\nConsulter le devis {devis.numero} : {lien}\n"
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
