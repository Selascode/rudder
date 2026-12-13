"""Client Stripe Billing (Checkout, Portail Client, vérification HMAC des webhooks)."""

import hashlib
import hmac
import time
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid4

import httpx

from app.core.config import MissingSettingError, get_settings


class StripeSignatureInvalide(ValueError):
    """En-tête Stripe-Signature absent, expiré ou invalide."""


def verifier_signature_stripe(
    payload: bytes, header: str | None, secret: str, *, tolerance_s: int = 300
) -> None:
    """Vérifie la signature Stripe `t=...,v1=...` en temps constant (HMAC-SHA256)."""
    if not header:
        raise StripeSignatureInvalide("En-tête Stripe-Signature manquant.")
    parties: dict[str, list[str]] = {}
    for segment in header.split(","):
        k, sep, v = segment.strip().partition("=")
        if sep:
            parties.setdefault(k, []).append(v)
    timestamps = parties.get("t")
    signatures = parties.get("v1")
    if not timestamps or not signatures:
        raise StripeSignatureInvalide("Format Stripe-Signature invalide.")
    try:
        ts = int(timestamps[0])
    except ValueError as exc:
        raise StripeSignatureInvalide("Horodatage Stripe invalide.") from exc
    if abs(int(time.time()) - ts) > tolerance_s:
        raise StripeSignatureInvalide("Signature Stripe expirée.")
    message = f"{ts}.".encode() + payload
    attendu = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(attendu, sig) for sig in signatures):
        raise StripeSignatureInvalide("Signature Stripe invalide.")


@dataclass(frozen=True, slots=True)
class SessionCheckoutOut:
    url: str
    session_id: str
    mode: str


@dataclass(frozen=True, slots=True)
class SessionPortailOut:
    url: str
    mode: str


class StripeClient(Protocol):
    async def creer_checkout(
        self,
        *,
        entreprise_id: UUID,
        email: str,
        customer_id: str | None,
        success_url: str,
        cancel_url: str,
        trial_days: int,
    ) -> SessionCheckoutOut: ...

    async def creer_portail(self, *, customer_id: str, return_url: str) -> SessionPortailOut: ...


class SimulateurStripeClient:
    """Mode local sans clé Stripe : génère des URLs de retour locales vers Mon Compte."""

    async def creer_checkout(
        self,
        *,
        entreprise_id: UUID,
        email: str,
        customer_id: str | None,
        success_url: str,
        cancel_url: str,
        trial_days: int,
    ) -> SessionCheckoutOut:
        get_settings().refuser_simulateur("STRIPE_MODE")
        _ = (entreprise_id, email, customer_id, cancel_url, trial_days)
        sid = f"cs_sim_{uuid4().hex[:16]}"
        sep = "&" if "?" in success_url else "?"
        return SessionCheckoutOut(
            url=f"{success_url}{sep}stripe=sim-checkout&session={sid}",
            session_id=sid,
            mode="simulateur",
        )

    async def creer_portail(self, *, customer_id: str, return_url: str) -> SessionPortailOut:
        get_settings().refuser_simulateur("STRIPE_MODE")
        _ = customer_id
        sep = "&" if "?" in return_url else "?"
        return SessionPortailOut(url=f"{return_url}{sep}stripe=sim-portail", mode="simulateur")


class HttpStripeClient:
    """Client Stripe Billing REST API (Carte bancaire + Prélèvement SEPA, essai 14 jours)."""

    async def creer_checkout(
        self,
        *,
        entreprise_id: UUID,
        email: str,
        customer_id: str | None,
        success_url: str,
        cancel_url: str,
        trial_days: int,
    ) -> SessionCheckoutOut:
        settings = get_settings()
        if settings.STRIPE_SECRET_KEY is None or not settings.STRIPE_PRICE_ID:
            raise MissingSettingError(
                "STRIPE_SECRET_KEY et STRIPE_PRICE_ID requis lorsque STRIPE_MODE=stripe"
            )
        data: dict[str, str] = {
            "mode": "subscription",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "client_reference_id": str(entreprise_id),
            "metadata[entreprise_id]": str(entreprise_id),
            "payment_method_types[0]": "card",
            "payment_method_types[1]": "sepa_debit",
            "line_items[0][price]": settings.STRIPE_PRICE_ID,
            "line_items[0][quantity]": "1",
            "subscription_data[trial_period_days]": str(trial_days),
            "subscription_data[metadata][entreprise_id]": str(entreprise_id),
            "locale": "fr",
        }
        if customer_id:
            data["customer"] = customer_id
        else:
            data["customer_email"] = email

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.stripe.com/v1/checkout/sessions",
                data=data,
                auth=(settings.STRIPE_SECRET_KEY.get_secret_value(), ""),
            )
            resp.raise_for_status()
            body = resp.json()
        return SessionCheckoutOut(
            url=str(body["url"]),
            session_id=str(body["id"]),
            mode="stripe",
        )

    async def creer_portail(self, *, customer_id: str, return_url: str) -> SessionPortailOut:
        settings = get_settings()
        if settings.STRIPE_SECRET_KEY is None:
            raise MissingSettingError("STRIPE_SECRET_KEY requis pour le portail client Stripe")
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.stripe.com/v1/billing_portal/sessions",
                data={"customer": customer_id, "return_url": return_url},
                auth=(settings.STRIPE_SECRET_KEY.get_secret_value(), ""),
            )
            resp.raise_for_status()
            body = resp.json()
        return SessionPortailOut(url=str(body["url"]), mode="stripe")


def get_stripe_client() -> StripeClient:
    if get_settings().STRIPE_MODE.strip().lower() == "stripe":
        return HttpStripeClient()
    return SimulateurStripeClient()
