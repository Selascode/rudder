"""Routes /interventions (rôle app_user + FORCE RLS, contexte tenant issu du JWT)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_tenant_db
from app.modules.m9_planning import service
from app.modules.m9_planning.schemas import (
    CompteurPlanning,
    InterventionCreate,
    InterventionOut,
    InterventionUpdate,
)

router = APIRouter(prefix="/interventions", tags=["planning"])
TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]


@router.get("", response_model=list[InterventionOut])
async def lister_interventions(
    s: TenantDb,
    du: Annotated[datetime | None, Query(description="Début de la plage (ISO 8601)")] = None,
    au: Annotated[datetime | None, Query(description="Fin de la plage (ISO 8601)")] = None,
) -> list[InterventionOut]:
    return await service.lister(s, du=du, au=au)


@router.get("/compteur-jour", response_model=CompteurPlanning)
async def compteur_planning_jour(s: TenantDb) -> CompteurPlanning:
    return await service.compteur_jour(s)


@router.get(
    "/calendrier.ics",
    responses={200: {"content": {"text/calendar": {"schema": {"type": "string"}}}}},
)
async def exporter_calendrier_ics(
    s: TenantDb,
    du: Annotated[datetime | None, Query(description="Début de la plage (ISO 8601)")] = None,
    au: Annotated[datetime | None, Query(description="Fin de la plage (ISO 8601)")] = None,
) -> Response:
    interventions = await service.lister(s, du=du, au=au)
    ics = service.generer_ics(interventions)
    return Response(
        content=ics,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="planning-rudder.ics"'},
    )


@router.post("", response_model=InterventionOut, status_code=status.HTTP_201_CREATED)
async def creer_intervention(data: InterventionCreate, s: TenantDb) -> InterventionOut:
    return await service.creer(s, data)


@router.patch("/{intervention_id}", response_model=InterventionOut)
async def modifier_intervention(
    intervention_id: UUID, data: InterventionUpdate, s: TenantDb
) -> InterventionOut:
    return await service.modifier(s, intervention_id, data)


@router.delete("/{intervention_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_intervention(intervention_id: UUID, s: TenantDb) -> Response:
    await service.supprimer(s, intervention_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
