"""Accès SQL de m11_abonnement (app_user FORCE RLS + auth_user SECURITY DEFINER webhooks)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession


async def lire_abonnement(s: AsyncSession) -> RowMapping | None:
    return (
        (
            await s.execute(
                text(
                    "SELECT id, entreprise_id, stripe_customer_id, stripe_subscription_id, "
                    "statut, plan_code, prix_ht_mensuel, prix_ttc_mensuel, moyen_paiement, "
                    "essai_debut_le, essai_fin_le, periode_courante_fin_le, "
                    "annulation_fin_periode, updated_at "
                    "FROM abonnement_stripe WHERE entreprise_id = app_entreprise_id()"
                )
            )
        )
        .mappings()
        .first()
    )


async def lire_entreprise_base(s: AsyncSession) -> RowMapping:
    return (
        (
            await s.execute(
                text(
                    "SELECT id, statut_abonnement, email_contact, created_at "
                    "FROM entreprise WHERE id = app_entreprise_id()"
                )
            )
        )
        .mappings()
        .one()
    )


async def lister_factures_abonnement(s: AsyncSession) -> list[RowMapping]:
    return list(
        (
            await s.execute(
                text(
                    "SELECT id, numero, montant_ht, montant_ttc, statut, pdf_url, emise_le "
                    "FROM facture_abonnement WHERE entreprise_id = app_entreprise_id() "
                    "ORDER BY emise_le DESC LIMIT 50"
                )
            )
        )
        .mappings()
        .all()
    )


async def synchroniser_tenant(
    s: AsyncSession,
    *,
    statut: str,
    stripe_customer_id: str | None = None,
    stripe_subscription_id: str | None = None,
    moyen_paiement: str | None = None,
    essai_fin_le: datetime | None = None,
    periode_fin_le: datetime | None = None,
    annulation_fin: bool = False,
) -> RowMapping:
    return (
        (
            await s.execute(
                text(
                    "SELECT * FROM synchroniser_abonnement_tenant("
                    "CAST(:st AS varchar(20)), CAST(:cid AS varchar(120)), "
                    "CAST(:sid AS varchar(120)), CAST(:mp AS varchar(20)), "
                    ":efin, :pfin, :ann)"
                ),
                {
                    "st": statut,
                    "cid": stripe_customer_id,
                    "sid": stripe_subscription_id,
                    "mp": moyen_paiement,
                    "efin": essai_fin_le,
                    "pfin": periode_fin_le,
                    "ann": annulation_fin,
                },
            )
        )
        .mappings()
        .one()
    )


async def inserer_facture_abonnement_simulee(
    s: AsyncSession,
    *,
    stripe_invoice_id: str,
    numero: str,
    montant_ht: Decimal,
    montant_ttc: Decimal,
    statut: str,
) -> None:
    await s.execute(
        text(
            "INSERT INTO facture_abonnement "
            "(entreprise_id, stripe_invoice_id, numero, montant_ht, montant_ttc, statut) "
            "VALUES (app_entreprise_id(), :iid, :num, :ht, :ttc, :st)"
        ),
        {
            "iid": stripe_invoice_id,
            "num": numero,
            "ht": montant_ht,
            "ttc": montant_ttc,
            "st": statut,
        },
    )


async def traiter_webhook(
    s: AsyncSession,
    *,
    event_id: str,
    type_event: str,
    entreprise_id: UUID | None,
    stripe_customer_id: str | None,
    stripe_subscription_id: str | None,
    statut: str | None,
    moyen_paiement: str | None,
    essai_fin_le: datetime | None,
    periode_fin_le: datetime | None,
    annulation_fin: bool,
    invoice_id: str | None = None,
    invoice_numero: str | None = None,
    invoice_ht: Decimal | None = None,
    invoice_ttc: Decimal | None = None,
    invoice_statut: str | None = None,
    invoice_pdf_url: str | None = None,
) -> bool:
    val = (
        await s.execute(
            text(
                "SELECT traiter_webhook_stripe("
                "CAST(:eid_ev AS varchar(120)), CAST(:tev AS varchar(120)), :ent_id, "
                "CAST(:cid AS varchar(120)), CAST(:sid AS varchar(120)), "
                "CAST(:st AS varchar(20)), CAST(:mp AS varchar(20)), :efin, :pfin, :ann, "
                "CAST(:iid AS varchar(120)), CAST(:inum AS varchar(60)), "
                ":iht, :ittc, CAST(:ist AS varchar(30)), CAST(:ipdf AS varchar(512)))"
            ),
            {
                "eid_ev": event_id,
                "tev": type_event,
                "ent_id": entreprise_id,
                "cid": stripe_customer_id,
                "sid": stripe_subscription_id,
                "st": statut,
                "mp": moyen_paiement,
                "efin": essai_fin_le,
                "pfin": periode_fin_le,
                "ann": annulation_fin,
                "iid": invoice_id,
                "inum": invoice_numero,
                "iht": invoice_ht,
                "ittc": invoice_ttc,
                "ist": invoice_statut,
                "ipdf": invoice_pdf_url,
            },
        )
    ).scalar_one()
    return bool(val)
