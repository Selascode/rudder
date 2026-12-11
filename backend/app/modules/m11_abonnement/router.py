"""Routes /abonnement (app_user + FORCE RLS) et /webhooks/stripe (auth_user)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_auth_db, get_tenant_context, get_tenant_db
from app.modules.m11_abonnement import service
from app.modules.m11_abonnement.schemas import (
    AbonnementDetailOut,
    CheckoutUrlOut,
    PortailUrlOut,
    SimulerAbonnementIn,
)
from app.modules.m11_abonnement.stripe_client import StripeClient, get_stripe_client

abo_router = APIRouter(prefix="/abonnement", tags=["abonnement"])
webhook_router = APIRouter(prefix="/webhooks", tags=["webhooks"])

Ctx = Annotated[TenantContext, Depends(get_tenant_context)]
TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]
AuthDb = Annotated[AsyncSession, Depends(get_auth_db)]
Stripe = Annotated[StripeClient, Depends(get_stripe_client)]


@abo_router.get("", response_model=AbonnementDetailOut)
async def get_abonnement(s: TenantDb) -> AbonnementDetailOut:
    return await service.lire_abonnement(s)


@abo_router.post("/checkout", response_model=CheckoutUrlOut)
async def post_checkout(ctx: Ctx, s: TenantDb, stripe: Stripe) -> CheckoutUrlOut:
    return await service.creer_checkout(s, ctx, stripe)


@abo_router.post("/portail", response_model=PortailUrlOut)
async def post_portail(ctx: Ctx, s: TenantDb, stripe: Stripe) -> PortailUrlOut:
    return await service.creer_portail(s, ctx, stripe)


@abo_router.post("/simuler", response_model=AbonnementDetailOut)
async def post_simuler(
    data: SimulerAbonnementIn, ctx: Ctx, s: TenantDb
) -> AbonnementDetailOut:
    return await service.simuler(s, ctx, data)


@webhook_router.post("/stripe")
async def webhook_stripe(
    request: Request,
    s: AuthDb,
    stripe_signature: Annotated[str | None, Header(alias="Stripe-Signature")] = None,
) -> dict[str, Any]:
    payload = await request.body()
    return await service.traiter_webhook_stripe(s, payload, stripe_signature)


router = APIRouter()
router.include_router(abo_router)
router.include_router(webhook_router)
