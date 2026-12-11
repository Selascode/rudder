"""Contrat lecture seule de m9_planning pour m4_clients (dossier client complet US-36)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["ResumeInterventionClient", "interventions_du_client"]


@dataclass(frozen=True, slots=True)
class ResumeInterventionClient:
    id: UUID
    titre: str
    date_debut: datetime
    date_fin: datetime
    statut: str
    chantier_id: UUID | None
    devis_id: UUID | None
    notes: str | None


async def interventions_du_client(
    s: AsyncSession, client_id: UUID
) -> tuple[ResumeInterventionClient, ...]:
    lignes = (
        (
            await s.execute(
                text(
                    "SELECT id, titre, date_debut, date_fin, statut, chantier_id, devis_id, notes "
                    "FROM intervention WHERE entreprise_id = app_entreprise_id() "
                    "AND client_id = :cid ORDER BY date_debut DESC, id DESC LIMIT 100"
                ),
                {"cid": client_id},
            )
        )
        .mappings()
        .all()
    )
    return tuple(
        ResumeInterventionClient(
            id=lg["id"],
            titre=str(lg["titre"]),
            date_debut=lg["date_debut"],
            date_fin=lg["date_fin"],
            statut=str(lg["statut"]),
            chantier_id=lg["chantier_id"],
            devis_id=lg["devis_id"],
            notes=lg["notes"],
        )
        for lg in lignes
    )
