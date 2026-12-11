"""Contrat lecture seule de m11_abonnement pour le back-office m7 (US-49)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["ResumeAbonnementBo", "abonnement_pilote"]


@dataclass(frozen=True, slots=True)
class ResumeAbonnementBo:
    statut: str
    moyen_paiement: str | None
    essai_fin_le: datetime | None
    periode_courante_fin_le: datetime | None
    stripe_lie: bool


async def abonnement_pilote(
    s: AsyncSession, entreprise_id: UUID
) -> ResumeAbonnementBo | None:
    row = (
        (
            await s.execute(
                text(
                    "SELECT statut, moyen_paiement, essai_fin_le, periode_courante_fin_le, "
                    "stripe_customer_id FROM abonnement_stripe WHERE entreprise_id = :eid"
                ),
                {"eid": entreprise_id},
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    return ResumeAbonnementBo(
        statut=str(row["statut"]),
        moyen_paiement=row["moyen_paiement"],
        essai_fin_le=row["essai_fin_le"],
        periode_courante_fin_le=row["periode_courante_fin_le"],
        stripe_lie=bool(row["stripe_customer_id"]),
    )
