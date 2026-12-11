"""Emails transactionnels : SMTP asynchrone (Mailpit en local, Scaleway TEM en production).

`EmailSender` est un protocole injectable (`Depends(get_email_sender)`) : les tests le
remplacent par une boîte d'envoi en mémoire, sans dépendre de Mailpit.

Scaleway TEM expose un relais SMTP (587, STARTTLS, identifiants API) : le même code
couvre donc local et production, seule la configuration change. Quand `SMTP_USER` est
défini, STARTTLS et l'authentification sont activés ; sinon (Mailpit) envoi en clair.
"""

import logging
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
from html import escape
from typing import Protocol
from urllib.parse import quote

import aiosmtplib

from app.core.config import MissingSettingError, Settings, get_settings

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 10


@dataclass(frozen=True, slots=True)
class PieceJointe:
    nom: str
    contenu: bytes
    type_mime: str  # « application/pdf »


@dataclass(frozen=True, slots=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str
    html: str
    pieces_jointes: tuple[PieceJointe, ...] = ()
    # Réponses du destinataire : adresse de l'artisan, jamais l'expéditeur technique.
    reply_to: str | None = None
    # Nom affiché (« Atelier Martin via Rudder ») ; l'adresse reste MAIL_FROM_EMAIL (SPF/DKIM).
    from_name: str | None = None


class EmailSender(Protocol):
    async def send(self, email: OutgoingEmail) -> None: ...


def build_message(email: OutgoingEmail, settings: Settings) -> EmailMessage:
    if not settings.MAIL_FROM_EMAIL:
        raise MissingSettingError("MAIL_FROM_EMAIL n'est pas défini")
    message = EmailMessage()
    message["From"] = formataddr(
        (email.from_name or settings.MAIL_FROM_NAME, settings.MAIL_FROM_EMAIL)
    )
    message["To"] = email.to
    message["Subject"] = email.subject
    if email.reply_to:
        message["Reply-To"] = email.reply_to
    message.set_content(email.text)
    message.add_alternative(email.html, subtype="html")
    for piece in email.pieces_jointes:
        principal, _, secondaire = piece.type_mime.partition("/")
        message.add_attachment(
            piece.contenu, maintype=principal, subtype=secondaire, filename=piece.nom
        )
    return message


class SmtpEmailSender:
    async def send(self, email: OutgoingEmail) -> None:
        settings = get_settings()
        if not settings.SMTP_HOST:
            raise MissingSettingError("SMTP_HOST n'est pas défini")
        authenticated = bool(settings.SMTP_USER)
        await aiosmtplib.send(
            build_message(email, settings),
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_USER if authenticated else None,
            password=settings.SMTP_PASSWORD.get_secret_value()
            if authenticated and settings.SMTP_PASSWORD
            else None,
            start_tls=authenticated,
            timeout=SMTP_TIMEOUT_SECONDS,
        )


def get_email_sender() -> EmailSender:
    return SmtpEmailSender()


async def send_safely(sender: EmailSender, email: OutgoingEmail) -> None:
    """Envoi en tâche de fond : un échec SMTP est journalisé (sans le jeton) mais ne
    remonte jamais au client, pour ne pas transformer une panne mail en erreur 500."""
    try:
        await sender.send(email)
    except Exception:
        logger.exception("Échec d'envoi de l'email transactionnel %r", email.subject)


# ---------------------------------------------------------------------------
# Gabarits (texte + HTML)
# ---------------------------------------------------------------------------


def _frontend_link(path: str, token: str) -> str:
    base = (get_settings().FRONTEND_URL or "").rstrip("/")
    return f"{base}{path}?token={quote(token, safe='')}"


def _html(titre: str, intro: str, bouton: str, lien: str, validite: str) -> str:
    return (
        '<div style="font-family:Arial,sans-serif;color:#17243A;max-width:520px">'
        f"<h2>{escape(titre)}</h2><p>{escape(intro)}</p>"
        f'<p><a href="{escape(lien, quote=True)}" style="background:#43BFA2;color:#17243A;'
        f'padding:12px 20px;border-radius:8px;text-decoration:none;font-weight:bold">'
        f"{escape(bouton)}</a></p>"
        f'<p style="color:#657588;font-size:13px">{escape(validite)}<br>'
        f"Si le bouton ne fonctionne pas, copiez ce lien : {escape(lien)}</p></div>"
    )


def verification_email(to: str, token: str) -> OutgoingEmail:
    lien = _frontend_link("/verification-email", token)
    intro = "Bienvenue sur Rudder. Confirmez votre adresse email pour activer votre compte."
    validite = "Ce lien est valable 24 heures et ne peut être utilisé qu'une seule fois."
    return OutgoingEmail(
        to=to,
        subject="Confirmez votre adresse email Rudder",
        text=f"{intro}\n\n{lien}\n\n{validite}\n",
        html=_html("Confirmez votre email", intro, "Confirmer mon email", lien, validite),
    )


def reinitialisation_mdp_email(to: str, token: str) -> OutgoingEmail:
    lien = _frontend_link("/reinitialisation-mot-de-passe", token)
    intro = "Vous avez demandé la réinitialisation de votre mot de passe Rudder."
    validite = (
        "Ce lien est valable 1 heure et ne peut être utilisé qu'une seule fois. "
        "Si vous n'êtes pas à l'origine de cette demande, ignorez cet email."
    )
    return OutgoingEmail(
        to=to,
        subject="Réinitialisation de votre mot de passe Rudder",
        text=f"{intro}\n\n{lien}\n\n{validite}\n",
        html=_html(
            "Réinitialiser votre mot de passe",
            intro,
            "Choisir un nouveau mot de passe",
            lien,
            validite,
        ),
    )


def invitation_collaborateur_email(to: str, token: str, nom_entreprise: str) -> OutgoingEmail:
    lien = _frontend_link("/invitation-collaborateur", token)
    intro = (
        f"Vous êtes invité(e) à rejoindre l'espace Rudder de {nom_entreprise} "
        "pour collaborer sur les devis et factures."
    )
    validite = "Ce lien d'invitation est valable 72 heures et ne peut être utilisé qu'une fois."
    return OutgoingEmail(
        to=to,
        subject=f"Invitation à rejoindre {nom_entreprise} sur Rudder",
        text=f"{intro}\n\n{lien}\n\n{validite}\n",
        html=_html(
            f"Invitation — {nom_entreprise}",
            intro,
            "Accepter l'invitation et créer mon mot de passe",
            lien,
            validite,
        ),
    )


def invitation_pilote_email(to: str, token: str, nom_entreprise: str | None) -> OutgoingEmail:
    """Compte pilote créé par l'équipe (US-47) : l'artisan choisit son mot de passe, puis
    accepte les CGU et la politique de confidentialité à sa première connexion (US-42)."""
    heures = get_settings().PILOTE_ACTIVATION_HEURES
    lien = f"{_frontend_link('/reinitialisation-mot-de-passe', token)}&invitation=1"
    pour = f" pour {nom_entreprise}" if nom_entreprise else ""
    intro = (
        f"L'équipe Rudder a préparé votre compte{pour}. "
        "Choisissez votre mot de passe pour commencer."
    )
    validite = f"Ce lien est valable {heures} heures et ne peut être utilisé qu'une seule fois."
    return OutgoingEmail(
        to=to,
        subject="Votre compte Rudder est prêt",
        text=f"{intro}\n\n{lien}\n\n{validite}\n",
        html=_html("Bienvenue sur Rudder", intro, "Choisir mon mot de passe", lien, validite),
    )


def _frontend_path(path: str) -> str:
    base = (get_settings().FRONTEND_URL or "").rstrip("/")
    return f"{base}{path}"


def notification_dictee_prete_email(to: str, prenom: str | None, devis_id: str) -> OutgoingEmail:
    """Notification neutre US-11 (devis prêt à vérifier) : aucun contenu métier, aucune
    transcription, aucun nom de client ni montant dans l'email."""
    lien = _frontend_path(f"/devis/{devis_id}/revision/1")
    salut = f"Bonjour {prenom}, " if prenom else "Bonjour, "
    intro = (
        f"{salut}votre devis issu de votre dictée est prêt à être vérifié. "
        "Relisez-le et validez-le dans Rudder avant de l'envoyer."
    )
    pied = "Vous pouvez désactiver ces emails depuis Confidentialité dans Rudder."
    return OutgoingEmail(
        to=to,
        subject="Votre devis Rudder est prêt à valider",
        text=f"{intro}\n\n{lien}\n\n{pied}\n",
        html=_html("Devis prêt à valider", intro, "Vérifier mon devis", lien, pied),
    )


def notification_dictee_erreur_email(to: str, prenom: str | None, demande_id: str) -> OutgoingEmail:
    """Notification neutre US-11 (échec du traitement) : aucun contenu métier dans l'email."""
    lien = _frontend_path(f"/devis/dictees/{demande_id}")
    salut = f"Bonjour {prenom}, " if prenom else "Bonjour, "
    intro = (
        f"{salut}une de vos dictées n'a pas pu être traitée. "
        "Vous pouvez relancer le traitement ou créer le devis à la main depuis Rudder."
    )
    pied = "Vous pouvez désactiver ces emails depuis Confidentialité dans Rudder."
    return OutgoingEmail(
        to=to,
        subject="Votre dictée Rudder n'a pas pu être traitée",
        text=f"{intro}\n\n{lien}\n\n{pied}\n",
        html=_html("Dictée à relancer", intro, "Voir la dictée", lien, pied),
    )
