"""Routes /clients, /chantiers et /pieces (rôle app_user + FORCE RLS, contexte tenant du JWT).

Pas de route DELETE sur /clients ou /chantiers (le MPD retire DELETE à app_user ;
désactivation via PATCH {actif: false}). Les photos et notes (`piece_jointe_note`) sont
supprimables via `DELETE /pieces/{piece_id}` (US-35).
"""

from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.modules.m4_clients import service
from app.modules.m4_clients.photo import TAILLE_MAX_OCTETS as PHOTO_MAX_OCTETS
from app.modules.m4_clients.schemas import (
    ChantierCreate,
    ChantierOut,
    ChantierUpdate,
    ClientCreate,
    ClientDetail,
    ClientOut,
    ClientUpdate,
    CompteurClients,
    DossierClientCompletOut,
    NoteCreate,
    PieceDossierOut,
    TypeClient,
)

router = APIRouter(tags=["clients"])

TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]
Connecte = Annotated[TenantContext, Depends(get_tenant_context)]


@router.get("/clients", response_model=list[ClientOut])
async def lister_clients(
    s: TenantDb,
    q: Annotated[str | None, Query(max_length=100, description="Contient (casse ignorée)")] = None,
    type_client: TypeClient | None = None,
    inclure_inactifs: bool = False,
    avec_devis_en_cours: Annotated[
        bool,
        Query(description="Ne garder que les clients ayant au moins un devis en cours (US-34)"),
    ] = False,
    decalage: Annotated[
        int, Query(ge=0, le=100_000, description="Clients à sauter (page suivante)")
    ] = 0,
) -> list[ClientOut]:
    """Clients de l'entreprise, triés par nom (200 au plus par page, paginable via `decalage`)."""
    return await service.lister_clients(
        s,
        q=q,
        type_client=type_client,
        inclure_inactifs=inclure_inactifs,
        avec_devis_en_cours=avec_devis_en_cours,
        decalage=decalage,
    )


# Déclarée avant /clients/{client_id} : « compteur » n'est pas un identifiant.
@router.get("/clients/compteur", response_model=CompteurClients)
async def compter_clients(s: TenantDb) -> CompteurClients:
    """Nombre de clients actifs (accueil E07)."""
    return await service.compter_clients(s)


@router.post("/clients", response_model=ClientDetail, status_code=status.HTTP_201_CREATED)
async def creer_client(data: ClientCreate, s: TenantDb) -> ClientDetail:
    return await service.creer_client(s, data)


@router.get("/clients/{client_id}", response_model=ClientDetail)
async def lire_client(client_id: UUID, s: TenantDb) -> ClientDetail:
    return await service.lire_client(s, client_id)


@router.get("/clients/{client_id}/dossier-complet", response_model=DossierClientCompletOut)
async def dossier_complet_client(client_id: UUID, s: TenantDb) -> DossierClientCompletOut:
    """US-36 : dossier client complet (KPI financiers, devis, factures, planning, chronologie)."""
    return await service.dossier_complet(s, client_id)


@router.patch("/clients/{client_id}", response_model=ClientDetail)
async def modifier_client(client_id: UUID, data: ClientUpdate, s: TenantDb) -> ClientDetail:
    return await service.modifier_client(s, client_id, data)


@router.post(
    "/clients/{client_id}/chantiers",
    response_model=ChantierOut,
    status_code=status.HTTP_201_CREATED,
)
async def ajouter_chantier(client_id: UUID, data: ChantierCreate, s: TenantDb) -> ChantierOut:
    return await service.ajouter_chantier(s, client_id, data)


@router.patch("/chantiers/{chantier_id}", response_model=ChantierOut)
async def modifier_chantier(chantier_id: UUID, data: ChantierUpdate, s: TenantDb) -> ChantierOut:
    return await service.modifier_chantier(s, chantier_id, data)


# ---------------------------------------------------------------------------
# Photos et notes du dossier client / chantier (US-35)
# ---------------------------------------------------------------------------


@router.get("/clients/{client_id}/pieces", response_model=list[PieceDossierOut])
async def lister_pieces(client_id: UUID, s: TenantDb) -> list[PieceDossierOut]:
    """Photos et notes rattachées au client ou à l'un de ses chantiers (US-35)."""
    return await service.lister_pieces(s, client_id)


@router.post(
    "/clients/{client_id}/notes",
    response_model=PieceDossierOut,
    status_code=status.HTTP_201_CREATED,
)
async def ajouter_note(client_id: UUID, data: NoteCreate, s: TenantDb) -> PieceDossierOut:
    """Ajoute une note au dossier du client ou à l'un de ses chantiers (US-35)."""
    return await service.ajouter_note(s, client_id, data)


@router.post(
    "/clients/{client_id}/photos",
    response_model=PieceDossierOut,
    status_code=status.HTTP_201_CREATED,
)
async def ajouter_photo(
    client_id: UUID,
    fichier: Annotated[UploadFile, File(description="Photo PNG ou JPG, 5 Mo au plus")],
    s: TenantDb,
    ctx: Connecte,
    chantier_id: UUID | None = None,
) -> PieceDossierOut:
    """Ajoute une photo au dossier client ou à l'un de ses chantiers (US-35, S3 privé)."""
    contenu = await fichier.read(PHOTO_MAX_OCTETS + 1)
    return await service.ajouter_photo(s, ctx, client_id, contenu, chantier_id=chantier_id)


@router.get(
    "/pieces/{piece_id}/contenu",
    response_class=Response,
    responses={
        200: {
            "content": {
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                "image/png": {"schema": {"type": "string", "format": "binary"}},
            }
        }
    },
)
async def lire_photo(piece_id: UUID, s: TenantDb, ctx: Connecte) -> Response:
    """Sert les octets d'une photo de dossier sous session et RLS (US-35)."""
    octets, type_mime = await service.lire_photo_contenu(s, ctx, piece_id)
    return Response(
        content=octets,
        media_type=type_mime,
        headers={
            "Cache-Control": "private, max-age=3600",
            "Content-Disposition": "inline",
        },
    )


@router.delete("/pieces/{piece_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_piece(
    piece_id: UUID, s: TenantDb, background: BackgroundTasks
) -> Response:
    """Supprime une photo ou une note de dossier client/chantier (US-35)."""
    cle_s3 = await service.supprimer_piece(s, piece_id)
    if cle_s3 is not None:
        background.add_task(service.supprimer_photo_s3_sans_echouer, cle_s3)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
