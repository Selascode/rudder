"""Routes /demandes (rôle app_user + FORCE RLS, contexte tenant issu du JWT).

Capture vocale ou écrite (US-08, US-08.1), envoi idempotent (US-10), suivi du traitement
et « Réessayer » (US-09). Le traitement lui-même est fait par le worker IA.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.modules.m2_ia import audio, service
from app.modules.m2_ia.schemas import (
    DemandeDetail,
    DemandeOut,
    SignalementCreate,
    SignalementOut,
    TexteSaisi,
    TypeSource,
)

router = APIRouter(prefix="/demandes", tags=["demandes"])

TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]
Ctx = Annotated[TenantContext, Depends(get_tenant_context)]


@router.post(
    "",
    response_model=DemandeOut,
    status_code=status.HTTP_202_ACCEPTED,
    responses={200: {"model": DemandeOut, "description": "Déjà reçue sous cette clé"}},
)
async def deposer_demande(
    idempotency_key: Annotated[UUID, Form(description="Clé générée par la PWA (US-10)")],
    type_source: Annotated[TypeSource, Form()],
    ctx: Ctx,
    s: TenantDb,
    response: Response,
    texte: Annotated[TexteSaisi | None, Form(description="Saisie écrite")] = None,
    duree_secondes: Annotated[int | None, Form(description="Durée du message vocal")] = None,
    fichier: Annotated[
        UploadFile | None, File(description="Message vocal (WebM, MP4, Ogg, MP3, WAV ; 20 Mo)")
    ] = None,
) -> DemandeOut:
    """202 : demande créée, traitée par le worker. 200 : déjà reçue (rien n'est refait).
    403 : consentement au traitement par l'IA absent ou retiré (création manuelle possible)."""
    # Lecture bornée : un octet de plus que la limite suffit à refuser le fichier.
    contenu = await fichier.read(audio.TAILLE_MAX_OCTETS + 1) if fichier is not None else None
    demande, creee = await service.deposer(
        s,
        ctx,
        idempotency_key=idempotency_key,
        type_source=type_source,
        texte=texte,
        duree_secondes=duree_secondes,
        contenu=contenu,
    )
    if not creee:
        response.status_code = status.HTTP_200_OK
    return demande


@router.get("", response_model=list[DemandeOut])
async def lister_demandes(s: TenantDb) -> list[DemandeOut]:
    """50 demandes les plus récentes de l'entreprise."""
    return await service.lister(s)


@router.get("/{demande_id}", response_model=DemandeDetail)
async def lire_demande(demande_id: UUID, s: TenantDb) -> DemandeDetail:
    return await service.lire(s, demande_id)


@router.get(
    "/{demande_id}/audio",
    response_class=Response,
    responses={
        200: {
            "content": {
                "audio/webm": {"schema": {"type": "string", "format": "binary"}},
                "audio/mp4": {"schema": {"type": "string", "format": "binary"}},
                "audio/ogg": {"schema": {"type": "string", "format": "binary"}},
                "audio/mpeg": {"schema": {"type": "string", "format": "binary"}},
                "audio/wav": {"schema": {"type": "string", "format": "binary"}},
            }
        }
    },
)
async def lire_audio_demande(demande_id: UUID, ctx: Ctx, s: TenantDb) -> Response:
    """Écoute de l'audio d'une dictée vocale (US-13, tant qu'il n'est pas purgé sous 7 j)."""
    octets, type_mime = await service.lire_audio(s, ctx, demande_id)
    return Response(
        content=octets,
        media_type=type_mime,
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/{demande_id}/reessayer", response_model=DemandeDetail)
async def reessayer_demande(demande_id: UUID, ctx: Ctx, s: TenantDb) -> DemandeDetail:
    """ERREUR -> ENVOYE (US-09). 409 si la demande n'est pas en erreur."""
    return await service.reessayer(s, ctx, demande_id)


@router.post("/{demande_id}/notification-vue", response_model=DemandeOut)
async def marquer_notification_vue(demande_id: UUID, s: TenantDb) -> DemandeOut:
    """Marque comme vue la notification in-app d'une demande (US-11)."""
    return await service.marquer_notification_vue(s, demande_id)


@router.post(
    "/{demande_id}/signalements",
    response_model=SignalementOut,
    status_code=status.HTTP_201_CREATED,
)
async def signaler_demande(
    demande_id: UUID, data: SignalementCreate, s: TenantDb
) -> SignalementOut:
    """Signale une erreur de transcription ou d'extraction IA (US-12)."""
    return await service.signaler(s, demande_id, data)
