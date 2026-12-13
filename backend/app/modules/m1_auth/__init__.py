"""Module m1_auth : inscription, connexion JWT, profil entreprise, consentements RGPD."""

from fastapi import APIRouter

from app.modules.m1_auth.router_auth import router as auth_router
from app.modules.m1_auth.router_equipe import router as equipe_router
from app.modules.m1_auth.router_feedback import router as feedback_router
from app.modules.m1_auth.router_profil import router as profil_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(profil_router)
router.include_router(equipe_router)
router.include_router(feedback_router)

__all__ = ["router"]
