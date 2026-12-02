"""Routes /prestations (rôle app_user + FORCE RLS, contexte tenant issu du JWT)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_tenant_db
from app.modules.m3_catalogue import service
from app.modules.m3_catalogue.schemas import PrestationCreate, PrestationOut, PrestationUpdate

router = APIRouter(prefix="/prestations", tags=["catalogue"])

TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]


@router.get("", response_model=list[PrestationOut])
async def lister_prestations(
    s: TenantDb,
    q: Annotated[str | None, Query(max_length=100, description="Contient (casse ignorée)")] = None,
    inclure_inactives: bool = False,
) -> list[PrestationOut]:
    """Prestations de l'entreprise, triées par désignation (200 au plus)."""
    return await service.lister(s, q=q, inclure_inactives=inclure_inactives)


@router.post("", response_model=PrestationOut, status_code=status.HTTP_201_CREATED)
async def creer_prestation(data: PrestationCreate, s: TenantDb) -> PrestationOut:
    return await service.creer(s, data)


@router.get("/{prestation_id}", response_model=PrestationOut)
async def lire_prestation(prestation_id: UUID, s: TenantDb) -> PrestationOut:
    return await service.lire(s, prestation_id)


@router.patch("/{prestation_id}", response_model=PrestationOut)
async def modifier_prestation(
    prestation_id: UUID, data: PrestationUpdate, s: TenantDb
) -> PrestationOut:
    return await service.modifier(s, prestation_id, data)
