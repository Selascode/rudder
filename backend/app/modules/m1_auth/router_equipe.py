"""Routes /equipe (US-03 multi-utilisateurs, app_user + FORCE RLS)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.core.mail import (
    EmailSender,
    get_email_sender,
    invitation_collaborateur_email,
    send_safely,
)
from app.modules.m1_auth import service
from app.modules.m1_auth.schemas import (
    ChangerRoleRequest,
    InviterCollaborateurRequest,
    MembreEquipeOut,
)

router = APIRouter(prefix="/equipe", tags=["equipe"])

Ctx = Annotated[TenantContext, Depends(get_tenant_context)]
TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]
Sender = Annotated[EmailSender, Depends(get_email_sender)]


@router.get("", response_model=list[MembreEquipeOut])
async def lister_equipe(ctx: Ctx, s: TenantDb) -> list[MembreEquipeOut]:
    return await service.lister_equipe(s, ctx)


@router.post("/inviter", response_model=MembreEquipeOut, status_code=status.HTTP_201_CREATED)
async def inviter_collaborateur(
    data: InviterCollaborateurRequest,
    ctx: Ctx,
    s: TenantDb,
    background: BackgroundTasks,
    sender: Sender,
) -> MembreEquipeOut:
    membre, raw_token, nom_ent = await service.inviter_membre(s, ctx, data)
    background.add_task(
        send_safely, sender, invitation_collaborateur_email(str(data.email), raw_token, nom_ent)
    )
    return membre


@router.patch("/{utilisateur_id}/role", response_model=MembreEquipeOut)
async def changer_role(
    utilisateur_id: UUID, data: ChangerRoleRequest, ctx: Ctx, s: TenantDb
) -> MembreEquipeOut:
    return await service.changer_role_membre(s, ctx, utilisateur_id, data)


@router.delete("/{utilisateur_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoquer_collaborateur(utilisateur_id: UUID, ctx: Ctx, s: TenantDb) -> Response:
    await service.revoquer_membre(s, ctx, utilisateur_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
