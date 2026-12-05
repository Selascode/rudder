"""Routes /clients et /chantiers (rôle app_user + FORCE RLS, contexte tenant issu du JWT).

Aucune route DELETE : le MPD retire DELETE à app_user sur `client` et `chantier` ;
la désactivation passe par PATCH {actif: false}.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_tenant_db
from app.modules.m4_clients import service
from app.modules.m4_clients.schemas import (
    ChantierCreate,
    ChantierOut,
    ChantierUpdate,
    ClientCreate,
    ClientDetail,
    ClientOut,
    ClientUpdate,
    CompteurClients,
    TypeClient,
)

router = APIRouter(tags=["clients"])

TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]


@router.get("/clients", response_model=list[ClientOut])
async def lister_clients(
    s: TenantDb,
    q: Annotated[str | None, Query(max_length=100, description="Contient (casse ignorée)")] = None,
    type_client: TypeClient | None = None,
    inclure_inactifs: bool = False,
) -> list[ClientOut]:
    """Clients de l'entreprise, triés par nom (200 au plus)."""
    return await service.lister_clients(
        s, q=q, type_client=type_client, inclure_inactifs=inclure_inactifs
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
