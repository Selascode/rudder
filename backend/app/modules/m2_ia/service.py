"""Règles métier de la capture (US-08, US-08.1, US-09, US-10, US-42).

* Envoi idempotent : la PWA rejoue la même `idempotency_key` tant qu'elle n'a pas de réponse ;
  la demande n'est créée qu'une fois (`uq_demande_idempotence`), l'audio rangé sous une clé
  dérivée de cette même clé (un renvoi écrase le même objet, aucun doublon dans S3).
* Rien ne part à l'IA sans consentement actif : CGU, politique de confidentialité et
  dictée, pour le vocal comme pour l'écrit (DEC-039). Sans lui : création manuelle (US-16).
* Une demande en ERREUR se relance (« Réessayer ») ; l'IA ne valide jamais rien (RG_01).
"""

from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import MissingSettingError, get_settings
from app.core.database import TenantContext
from app.core.storage import StorageError, deposer_objet, lire_objet
from app.modules.m1_auth import contrat as m1
from app.modules.m2_ia import audio
from app.modules.m2_ia import repository as repo
from app.modules.m2_ia.schemas import (
    DemandeDetail,
    DemandeOut,
    SignalementCreate,
    SignalementOut,
    TypeSource,
)
from app.modules.m5_devis import contrat as m5

CONSENTEMENT_REQUIS = (
    "Acceptez d'abord le traitement de vos dictées par l'IA. "
    "Vous pouvez aussi créer le devis à la main."
)
_INTROUVABLE = "Demande introuvable"
_PAS_EN_ERREUR = "Seule une demande en erreur peut être relancée."
_CONTENU_EFFACE = (
    "Le contenu de cette dictée a été effacé (conservation limitée) : dictez à nouveau ou "
    "créez le devis à la main."
)


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def prefixe_audios(entreprise_id: UUID) -> str:
    return f"{get_settings().S3_PREFIX_AUDIOS}{entreprise_id}/"


def _demande(ligne: RowMapping, devis_id: UUID | None) -> DemandeOut:
    return DemandeOut.model_validate({**ligne, "devis_id": devis_id})


async def _avec_devis(s: AsyncSession, lignes: list[RowMapping]) -> list[DemandeOut]:
    devis = await m5.devis_des_demandes(s, [ligne["id"] for ligne in lignes])
    return [_demande(ligne, devis.get(ligne["id"])) for ligne in lignes]


async def _exiger_consentement(s: AsyncSession, ctx: TenantContext) -> None:
    if not await m1.consentement_ia_actif(s, ctx.utilisateur_id):
        raise _http(status.HTTP_403_FORBIDDEN, CONSENTEMENT_REQUIS)


def _verifier_contenu(
    type_source: TypeSource, texte: str | None, duree_secondes: int | None, contenu: bytes | None
) -> None:
    if type_source == "ECRIT":
        if texte is None or contenu is not None or duree_secondes is not None:
            raise _http(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Saisie écrite : le texte seul est attendu."
            )
        return
    if contenu is None or texte is not None:
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Message vocal : le fichier audio seul est attendu.",
        )
    if duree_secondes is None or not 0 < duree_secondes <= audio.DUREE_MAX_SECONDES:
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Durée du message invalide ({audio.DUREE_MAX_SECONDES // 60} min max).",
        )
    if len(contenu) > audio.TAILLE_MAX_OCTETS:
        raise _http(status.HTTP_413_CONTENT_TOO_LARGE, "Enregistrement trop volumineux.")


async def _deposer_audio(ctx: TenantContext, idempotency_key: UUID, contenu: bytes) -> str:
    format_audio = audio.reconnaitre(contenu)
    if format_audio is None:
        raise _http(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Format audio non reconnu (WebM, MP4, Ogg…)."
        )
    cle = f"{prefixe_audios(ctx.entreprise_id)}{idempotency_key}.{format_audio.extension}"
    try:
        await deposer_objet(cle, contenu, format_audio.type_mime)
    except StorageError:
        raise _http(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Stockage indisponible : réessayez plus tard."
        ) from None
    return cle


async def deposer(
    s: AsyncSession,
    ctx: TenantContext,
    *,
    idempotency_key: UUID,
    type_source: TypeSource,
    texte: str | None,
    duree_secondes: int | None,
    contenu: bytes | None,
) -> tuple[DemandeOut, bool]:
    """Demande créée (True) ou déjà reçue sous cette clé (False, rien n'est refait)."""
    existante = await repo.par_cle(s, idempotency_key)
    if existante is not None:
        return (await _avec_devis(s, [existante]))[0], False
    _verifier_contenu(type_source, texte, duree_secondes, contenu)
    await _exiger_consentement(s, ctx)
    cle = await _deposer_audio(ctx, idempotency_key, contenu) if contenu is not None else None

    demande_id = await repo.inserer(
        s,
        utilisateur_id=ctx.utilisateur_id,
        type_source=type_source,
        idempotency_key=idempotency_key,
    )
    if demande_id is None:  # même clé reçue en parallèle : l'autre requête l'a créée
        concurrente = await repo.par_cle(s, idempotency_key)
        if concurrente is None:
            raise _http(status.HTTP_409_CONFLICT, "Envoi en cours : réessayez.")
        return (await _avec_devis(s, [concurrente]))[0], False
    retention = timedelta(days=get_settings().RGPD_AUDIO_RETENTION_DAYS)
    if cle is not None and duree_secondes is not None:
        await repo.inserer_vocal(
            s, demande_id, cle=cle, duree_secondes=duree_secondes, retention=retention
        )
    elif texte is not None:
        await repo.inserer_ecrit(s, demande_id, texte, retention=retention)
    return await lire_resume(s, demande_id), True


async def lister(s: AsyncSession) -> list[DemandeOut]:
    return await _avec_devis(s, await repo.lister(s))


async def lire_resume(s: AsyncSession, demande_id: UUID) -> DemandeOut:
    detail = await lire(s, demande_id)
    return DemandeOut.model_validate(detail.model_dump(include=set(DemandeOut.model_fields)))


_PAS_TRAITEE = "Vous pourrez signaler une erreur une fois le traitement terminé."
_MAX_SIGNALEMENTS_PAR_DEMANDE = 5
_TROP_DE_SIGNALEMENTS = "Cette dictée a déjà été signalée plusieurs fois."


async def lire(s: AsyncSession, demande_id: UUID) -> DemandeDetail:
    ligne = await repo.lire(s, demande_id)
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
    devis = await m5.devis_des_demandes(s, [demande_id])
    signalements = await repo.lister_signalements_demande(s, demande_id)
    return DemandeDetail.model_validate(
        {
            **ligne,
            "devis_id": devis.get(demande_id),
            "audio_disponible": ligne["fichier_audio_url"] is not None,
            "signalements": [SignalementOut.model_validate(dict(r)) for r in signalements],
        }
    )


async def lire_audio(
    s: AsyncSession, ctx: TenantContext, demande_id: UUID
) -> tuple[bytes, str]:
    """Lit les octets audio d'une dictée vocale sur S3 tant qu'elle n'est pas purgée (US-13)."""
    ligne = await repo.lire(s, demande_id)
    if ligne is None or not ligne["fichier_audio_url"]:
        raise _http(status.HTTP_404_NOT_FOUND, "Audio indisponible ou déjà effacé (7 jours).")
    cle = str(ligne["fichier_audio_url"])
    if not cle.startswith(prefixe_audios(ctx.entreprise_id)):
        raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
    fmt = audio.format_de_la_cle(cle)
    type_mime = fmt.type_mime if fmt is not None else "application/octet-stream"
    try:
        octets = await lire_objet(cle)
    except (StorageError, MissingSettingError):
        raise _http(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Stockage indisponible : réessayez plus tard."
        ) from None
    return octets, type_mime


async def marquer_notification_vue(s: AsyncSession, demande_id: UUID) -> DemandeOut:
    """Accusé de lecture du bandeau in-app (US-11) ; idempotent."""
    ligne = await repo.marquer_notification_vue(s, demande_id)
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
    return (await _avec_devis(s, [ligne]))[0]


async def signaler(s: AsyncSession, demande_id: UUID, data: SignalementCreate) -> SignalementOut:
    """Signale une erreur de transcription ou d'extraction (US-12)."""
    ligne = await repo.lire(s, demande_id, verrouiller=True)
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
    if ligne["statut"] not in ("PRET", "ERREUR"):
        raise _http(status.HTTP_409_CONFLICT, _PAS_TRAITEE)
    existants = await repo.lister_signalements_demande(s, demande_id)
    if len(existants) >= _MAX_SIGNALEMENTS_PAR_DEMANDE:
        raise _http(status.HTTP_409_CONFLICT, _TROP_DE_SIGNALEMENTS)
    cree = await repo.inserer_signalement(
        s, demande_id, objet=data.objet, commentaire=data.commentaire
    )
    return SignalementOut.model_validate(dict(cree))


async def reessayer(s: AsyncSession, ctx: TenantContext, demande_id: UUID) -> DemandeDetail:
    """ERREUR -> ENVOYE : la demande repart dans la file (US-09)."""
    ligne = await repo.lire(s, demande_id, verrouiller=True)
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
    if ligne["statut"] != "ERREUR":
        raise _http(status.HTTP_409_CONFLICT, _PAS_EN_ERREUR)
    # Purge M8 (US-45, DEC-041) : plus de texte (transcription ou saisie), ni d'audio.
    if not ligne["texte"] and ligne["fichier_audio_url"] is None:
        raise _http(status.HTTP_409_CONFLICT, _CONTENU_EFFACE)
    await _exiger_consentement(s, ctx)
    await repo.changer_statut(s, demande_id, de=("ERREUR",), vers="ENVOYE")
    return await lire(s, demande_id)
