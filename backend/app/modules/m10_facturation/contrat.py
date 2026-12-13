"""Contrat lecture seule de m10_facturation pour m4_clients (US-36) et m1_auth (export RGPD)."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m10_facturation.repository import JOINTURE_AVOIRS, STATUT

__all__ = ["ResumeFactureClient", "exporter_factures", "factures_du_client"]


@dataclass(frozen=True, slots=True)
class ResumeFactureClient:
    id: UUID
    numero: str | None
    type_facture: str
    statut: str
    objet: str | None
    total_ttc: Decimal
    montant_regle_ttc: Decimal
    montant_avoirs_ttc: Decimal
    pdp_statut: str
    date_emission: date | None
    date_echeance: date | None
    created_at: datetime


async def factures_du_client(s: AsyncSession, client_id: UUID) -> tuple[ResumeFactureClient, ...]:
    lignes = (
        (
            await s.execute(
                text(
                    f"SELECT f.id, f.numero, f.type_facture, {STATUT} AS statut, f.objet, "
                    "f.total_ttc, f.montant_regle_ttc, av.ttc AS montant_avoirs_ttc, "
                    "f.pdp_statut, f.date_emission, f.date_echeance, f.created_at "
                    f"FROM facture f {JOINTURE_AVOIRS} "
                    "WHERE f.entreprise_id = app_entreprise_id() AND f.client_id = :cid "
                    "ORDER BY f.created_at DESC, f.id DESC LIMIT 100"
                ),
                {"cid": client_id},
            )
        )
        .mappings()
        .all()
    )
    return tuple(
        ResumeFactureClient(
            id=lg["id"],
            numero=lg["numero"],
            type_facture=str(lg["type_facture"]),
            statut=str(lg["statut"]),
            objet=lg["objet"],
            total_ttc=lg["total_ttc"],
            montant_regle_ttc=lg["montant_regle_ttc"],
            montant_avoirs_ttc=lg["montant_avoirs_ttc"],
            pdp_statut=str(lg["pdp_statut"]),
            date_emission=lg["date_emission"],
            date_echeance=lg["date_echeance"],
            created_at=lg["created_at"],
        )
        for lg in lignes
    )


async def exporter_factures(s: AsyncSession) -> list[dict[str, object]]:
    """Export RGPD (US-46) : factures et avoirs de l'entreprise sous RLS."""
    rows = (
        (
            await s.execute(
                text(
                    "SELECT id, numero, type_facture, statut, objet, date_emission, "
                    "date_echeance, total_ht, total_tva, total_ttc, montant_regle_ttc, "
                    "pdp_statut, created_at "
                    "FROM facture WHERE entreprise_id = app_entreprise_id() "
                    "ORDER BY created_at DESC"
                )
            )
        )
        .mappings()
        .all()
    )
    return [
        {
            "id": str(r["id"]),
            "numero": r["numero"],
            "type_facture": r["type_facture"],
            "statut": r["statut"],
            "objet": r["objet"],
            "date_emission": r["date_emission"].isoformat() if r["date_emission"] else None,
            "date_echeance": r["date_echeance"].isoformat() if r["date_echeance"] else None,
            "total_ht": str(r["total_ht"]),
            "total_tva": str(r["total_tva"]),
            "total_ttc": str(r["total_ttc"]),
            "montant_regle_ttc": str(r["montant_regle_ttc"]),
            "pdp_statut": r["pdp_statut"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]
