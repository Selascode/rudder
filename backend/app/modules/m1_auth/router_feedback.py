"""Routes /feedback pour la collecte des retours bêta des testeurs (FORCE RLS)."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.modules.m1_auth.schemas import FeedbackCreate, FeedbackOut

router = APIRouter(tags=["feedback"])

Ctx = Annotated[TenantContext, Depends(get_tenant_context)]
TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]


@router.post("/feedback", status_code=status.HTTP_201_CREATED, response_model=FeedbackOut)
async def creer_feedback(
    data: FeedbackCreate, ctx: Ctx, s: TenantDb
) -> FeedbackOut:
    """Enregistre un retour bêta rattaché à l'entreprise et à l'utilisateur courant."""
    ligne = (
        (
            await s.execute(
                text(
                    "INSERT INTO feedback_beta "
                    "  (entreprise_id, utilisateur_id, categorie, note, page, "
                    "   plateforme, viewport, message) "
                    "VALUES (:eid, :uid, :cat, :note, :page, :plat, :vp, :msg) "
                    "RETURNING id, categorie, note, page, plateforme, viewport, "
                    "          message, created_at"
                ),
                {
                    "eid": ctx.entreprise_id,
                    "uid": ctx.utilisateur_id,
                    "cat": data.categorie,
                    "note": data.note,
                    "page": data.page,
                    "plat": data.plateforme,
                    "vp": data.viewport,
                    "msg": data.message,
                },
            )
        )
        .mappings()
        .one()
    )
    return FeedbackOut.model_validate(dict(ligne))


@router.get("/feedback", response_model=list[FeedbackOut])
async def lister_feedbacks(s: TenantDb) -> list[FeedbackOut]:
    """Liste les derniers retours bêta envoyés par l'entreprise courante."""
    lignes = (
        (
            await s.execute(
                text(
                    "SELECT id, categorie, note, page, plateforme, viewport, "
                    "       message, created_at "
                    "FROM feedback_beta "
                    "ORDER BY created_at DESC LIMIT 50"
                )
            )
        )
        .mappings()
        .all()
    )
    return [FeedbackOut.model_validate(dict(lg)) for lg in lignes]
