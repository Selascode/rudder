"""Logique métier de m11_abonnement : Stripe Billing 19,99 EUR HT/mois + essai 14 j."""

import json
import math
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal, cast
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import MissingSettingError, get_settings
from app.core.database import TenantContext
from app.modules.m11_abonnement import repository as repo
from app.modules.m11_abonnement.schemas import (
    AbonnementDetailOut,
    CheckoutUrlOut,
    FactureAbonnementOut,
    MoyenPaiement,
    PortailUrlOut,
    SimulerAbonnementIn,
    StatutAbonnement,
)
from app.modules.m11_abonnement.stripe_client import (
    StripeClient,
    StripeSignatureInvalide,
    verifier_signature_stripe,
)

PLAN_CODE = "RUDDER_PRO_MENSUEL"
PRIX_HT = Decimal("19.99")
PRIX_TTC = Decimal("23.99")
ESSAI_JOURS = 14


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def _jours_restants(essai_fin_le: datetime | None, statut: str) -> int | None:
    if essai_fin_le is None or statut != "ESSAI":
        return None
    delta = (essai_fin_le - datetime.now(UTC)).total_seconds()
    return max(0, math.ceil(delta / 86400))


def _statut_valide(val: str) -> StatutAbonnement:
    if val in ("ESSAI", "ACTIF", "IMPAYE", "SUSPENDU", "ANNULE"):
        return cast(StatutAbonnement, val)
    return "ACTIF"


def _moyen_valide(val: str | None) -> MoyenPaiement | None:
    if val in ("CARD", "SEPA_DEBIT"):
        return cast(MoyenPaiement, val)
    return None


def _detail_out(abo: RowMapping, factures: list[RowMapping]) -> AbonnementDetailOut:
    settings = get_settings()
    mode: Literal["simulateur", "stripe"] = (
        "stripe" if settings.STRIPE_MODE.strip().lower() == "stripe" else "simulateur"
    )
    statut = _statut_valide(str(abo["statut"]))
    essai_fin = abo["essai_fin_le"]
    return AbonnementDetailOut(
        statut=statut,
        mode=mode,
        plan_code=str(abo["plan_code"]),
        prix_ht_mensuel=abo["prix_ht_mensuel"],
        prix_ttc_mensuel=abo["prix_ttc_mensuel"],
        moyen_paiement=_moyen_valide(abo["moyen_paiement"]),
        essai_fin_le=essai_fin,
        jours_essai_restants=_jours_restants(essai_fin, statut),
        periode_courante_fin_le=abo["periode_courante_fin_le"],
        annulation_fin_periode=bool(abo["annulation_fin_periode"]),
        stripe_configure=bool(
            settings.STRIPE_SECRET_KEY is not None and settings.STRIPE_PRICE_ID
        ),
        factures=[FactureAbonnementOut.model_validate(dict(f)) for f in factures],
    )


async def lire_abonnement(s: AsyncSession) -> AbonnementDetailOut:
    abo = await repo.lire_abonnement(s)
    if abo is None:
        ent = await repo.lire_entreprise_base(s)
        statut_ent = str(ent["statut_abonnement"])
        statut_init = statut_ent if statut_ent != "CLOTURE" else "ANNULE"
        essai_fin = (
            ent["created_at"] + timedelta(days=ESSAI_JOURS)
            if statut_init == "ESSAI"
            else None
        )
        abo = await repo.synchroniser_tenant(
            s, statut=statut_init, essai_fin_le=essai_fin
        )
    factures = await repo.lister_factures_abonnement(s)
    return _detail_out(abo, factures)


async def creer_checkout(
    s: AsyncSession, ctx: TenantContext, stripe: StripeClient
) -> CheckoutUrlOut:
    if ctx.role != "PROPRIETAIRE":
        raise _http(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire de l'entreprise.")
    abo = await repo.lire_abonnement(s)
    ent = await repo.lire_entreprise_base(s)
    base = (get_settings().FRONTEND_URL or "http://localhost:5173").rstrip("/")
    retour = f"{base}/mon-compte"
    try:
        sess = await stripe.creer_checkout(
            entreprise_id=ctx.entreprise_id,
            email=str(ent["email_contact"] or f"entreprise-{ctx.entreprise_id}@rudder.fr"),
            customer_id=str(abo["stripe_customer_id"])
            if abo and abo["stripe_customer_id"]
            else None,
            success_url=retour,
            cancel_url=retour,
            trial_days=get_settings().STRIPE_TRIAL_DAYS,
        )
    except MissingSettingError as exc:
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    return CheckoutUrlOut(url=sess.url, session_id=sess.session_id, mode=sess.mode)


async def creer_portail(
    s: AsyncSession, ctx: TenantContext, stripe: StripeClient
) -> PortailUrlOut:
    if ctx.role != "PROPRIETAIRE":
        raise _http(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire de l'entreprise.")
    abo = await repo.lire_abonnement(s)
    cid = str(abo["stripe_customer_id"]) if abo and abo["stripe_customer_id"] else None
    if cid is None:
        if get_settings().STRIPE_MODE.strip().lower() == "stripe":
            raise _http(
                status.HTTP_409_CONFLICT,
                "Souscrivez d'abord à l'abonnement avant d'ouvrir le portail de facturation.",
            )
        cid = f"cus_sim_{str(ctx.entreprise_id)[:8]}"
    base = (get_settings().FRONTEND_URL or "http://localhost:5173").rstrip("/")
    try:
        portail = await stripe.creer_portail(customer_id=cid, return_url=f"{base}/mon-compte")
    except MissingSettingError as exc:
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    return PortailUrlOut(url=portail.url, mode=portail.mode)


async def simuler(
    s: AsyncSession, ctx: TenantContext, data: SimulerAbonnementIn
) -> AbonnementDetailOut:
    settings = get_settings()
    if settings.APP_ENV != "development" or settings.STRIPE_MODE.strip().lower() != "simulateur":
        raise _http(status.HTTP_403_FORBIDDEN, "Simulation désactivée en mode Stripe réel.")
    if ctx.role != "PROPRIETAIRE":
        raise _http(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire de l'entreprise.")

    maintenant = datetime.now(UTC)
    cid = f"cus_sim_{str(ctx.entreprise_id)[:8]}"
    sid = f"sub_sim_{str(ctx.entreprise_id)[:8]}"

    if data.action == "DEMARRER_ESSAI":
        await repo.synchroniser_tenant(
            s,
            statut="ESSAI",
            stripe_customer_id=cid,
            stripe_subscription_id=sid,
            essai_fin_le=maintenant + timedelta(days=ESSAI_JOURS),
            periode_fin_le=maintenant + timedelta(days=ESSAI_JOURS),
        )
    elif data.action in ("ACTIVER_CB", "ACTIVER_SEPA"):
        moyen = "CARD" if data.action == "ACTIVER_CB" else "SEPA_DEBIT"
        await repo.synchroniser_tenant(
            s,
            statut="ACTIF",
            stripe_customer_id=cid,
            stripe_subscription_id=sid,
            moyen_paiement=moyen,
            periode_fin_le=maintenant + timedelta(days=30),
        )
        uid_hex = uuid4().hex[:8].upper()
        await repo.inserer_facture_abonnement_simulee(
            s,
            stripe_invoice_id=f"in_sim_{uid_hex}",
            numero=f"RUD-{maintenant.year}-{uid_hex[:5]}",
            montant_ht=PRIX_HT,
            montant_ttc=PRIX_TTC,
            statut="paid",
        )
    elif data.action == "SIMULER_IMPAYE":
        await repo.synchroniser_tenant(
            s,
            statut="IMPAYE",
            stripe_customer_id=cid,
            stripe_subscription_id=sid,
        )
    elif data.action == "ANNULER":
        await repo.synchroniser_tenant(
            s,
            statut="ANNULE",
            stripe_customer_id=cid,
            stripe_subscription_id=sid,
            annulation_fin=True,
        )

    return await lire_abonnement(s)


_STRIPE_STATUTS = {
    "trialing": "ESSAI",
    "active": "ACTIF",
    "past_due": "IMPAYE",
    "unpaid": "IMPAYE",
    "canceled": "ANNULE",
    "incomplete_expired": "ANNULE",
}


def _dt_unix(val: Any) -> datetime | None:
    if isinstance(val, int) and val > 0:
        return datetime.fromtimestamp(val, tz=UTC)
    return None


def _uuid_ou_none(val: Any) -> UUID | None:
    if isinstance(val, str):
        try:
            return UUID(val)
        except ValueError:
            return None
    return None


async def traiter_webhook_stripe(
    s: AsyncSession, payload: bytes, signature_header: str | None
) -> dict[str, Any]:
    settings = get_settings()
    secret = (
        settings.STRIPE_WEBHOOK_SECRET.get_secret_value()
        if settings.STRIPE_WEBHOOK_SECRET
        else None
    )
    if secret:
        try:
            verifier_signature_stripe(payload, signature_header, secret)
        except StripeSignatureInvalide as exc:
            raise _http(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    elif settings.APP_ENV != "development":
        raise _http(
            status.HTTP_503_SERVICE_UNAVAILABLE, "STRIPE_WEBHOOK_SECRET requis hors développement."
        )

    try:
        event = json.loads(payload.decode("utf-8"))
    except Exception:
        raise _http(status.HTTP_400_BAD_REQUEST, "Charge utile JSON invalide.") from None

    event_id = str(event.get("id") or "")
    type_event = str(event.get("type") or "")
    obj = event.get("data", {}).get("object", {})
    if not event_id or not type_event or not isinstance(obj, dict):
        raise _http(status.HTTP_400_BAD_REQUEST, "Événement Stripe incomplet.")

    meta_raw = obj.get("metadata")
    meta: dict[str, Any] = meta_raw if isinstance(meta_raw, dict) else {}
    entreprise_id = _uuid_ou_none(obj.get("client_reference_id")) or _uuid_ou_none(
        meta.get("entreprise_id")
    )
    customer_id = str(obj["customer"]) if obj.get("customer") else None
    sub_id = str(obj["subscription"]) if obj.get("subscription") else None
    statut: str | None = None
    moyen: str | None = None
    essai_fin: datetime | None = None
    periode_fin: datetime | None = None
    annul = False
    inv_id: str | None = None
    inv_num: str | None = None
    inv_ht: Decimal | None = None
    inv_ttc: Decimal | None = None
    inv_st: str | None = None
    inv_pdf: str | None = None

    if type_event == "checkout.session.completed":
        statut = "ESSAI" if settings.STRIPE_TRIAL_DAYS > 0 else "ACTIF"
        types_pm = obj.get("payment_method_types") or []
        if "sepa_debit" in types_pm and "card" not in types_pm:
            moyen = "SEPA_DEBIT"
        elif "card" in types_pm:
            moyen = "CARD"
    elif type_event.startswith("customer.subscription."):
        sub_id = str(obj.get("id") or sub_id or "") or None
        statut = _STRIPE_STATUTS.get(str(obj.get("status") or ""), "ACTIF")
        essai_fin = _dt_unix(obj.get("trial_end"))
        periode_fin = _dt_unix(obj.get("current_period_end"))
        annul = bool(obj.get("cancel_at_period_end", False))
    elif type_event == "invoice.paid":
        statut = "ACTIF"
        inv_id = str(obj.get("id") or "") or None
        inv_num = str(obj.get("number") or inv_id or "") or None
        centimes = obj.get("amount_paid")
        inv_ttc = (
            (Decimal(int(centimes)) / Decimal(100)).quantize(Decimal("0.01"))
            if isinstance(centimes, int)
            else PRIX_TTC
        )
        inv_ht = PRIX_HT
        inv_st = "paid"
        inv_pdf = str(obj.get("invoice_pdf") or "") or None
    elif type_event == "invoice.payment_failed":
        statut = "IMPAYE"
        inv_id = str(obj.get("id") or "") or None
        inv_num = str(obj.get("number") or inv_id or "") or None
        inv_ht = PRIX_HT
        inv_ttc = PRIX_TTC
        inv_st = "open"

    traite = await repo.traiter_webhook(
        s,
        event_id=event_id,
        type_event=type_event,
        entreprise_id=entreprise_id,
        stripe_customer_id=customer_id,
        stripe_subscription_id=sub_id,
        statut=statut,
        moyen_paiement=moyen,
        essai_fin_le=essai_fin,
        periode_fin_le=periode_fin,
        annulation_fin=annul,
        invoice_id=inv_id,
        invoice_numero=inv_num,
        invoice_ht=inv_ht,
        invoice_ttc=inv_ttc,
        invoice_statut=inv_st,
        invoice_pdf_url=inv_pdf,
    )
    return {"recu": True, "traite": traite}
