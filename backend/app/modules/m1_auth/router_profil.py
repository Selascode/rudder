"""Routes authentifiées /me, /entreprise, /consentements (rôle ``app_user`` + FORCE RLS).

Chaque route reçoit une session ouverte par ``get_tenant_db`` : le contexte tenant
(``app.entreprise_id`` / ``app.utilisateur_id``) provient exclusivement du JWT.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.modules.m1_auth import service
from app.modules.m1_auth.schemas import (
    ConsentementCreate,
    ConsentementOut,
    EntrepriseOut,
    EntrepriseUpdate,
    MeOut,
)

router = APIRouter(tags=["profil"])

Ctx = Annotated[TenantContext, Depends(get_tenant_context)]
TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]


@router.get("/me", response_model=MeOut)
async def me(ctx: Ctx, s: TenantDb) -> MeOut:
    return await service.get_me(s, ctx)


@router.patch("/entreprise", response_model=EntrepriseOut)
async def patch_entreprise(data: EntrepriseUpdate, ctx: Ctx, s: TenantDb) -> EntrepriseOut:
    return await service.update_entreprise(s, ctx, data)


@router.get("/consentements", response_model=list[ConsentementOut])
async def get_consentements(ctx: Ctx, s: TenantDb) -> list[ConsentementOut]:
    rows = await service.lister_consentements(s, ctx)
    return [ConsentementOut.model_validate(r) for r in rows]


@router.post("/consentements", response_model=ConsentementOut, status_code=status.HTTP_201_CREATED)
async def post_consentement(
    data: ConsentementCreate, request: Request, ctx: Ctx, s: TenantDb
) -> ConsentementOut:
    row = await service.enregistrer_consentement(
        s,
        ctx,
        data,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return ConsentementOut.model_validate(row)
