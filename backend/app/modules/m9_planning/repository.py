"""Accès SQL du module m9_planning (rôle app_user + FORCE RLS)."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

_COLONNES = """
  i.id, i.titre, i.date_debut, i.date_fin, i.statut, i.notes,
  i.client_id, c.nom_ou_raison_sociale AS client_nom,
  i.chantier_id, ch.libelle AS chantier_libelle,
  coalesce(ch.adresse_chantier, c.adresse_facturation) AS chantier_adresse,
  i.devis_id, i.created_at, i.updated_at
"""

_JOINTURES = """
  FROM intervention i
  LEFT JOIN client c ON c.id = i.client_id
  LEFT JOIN chantier ch ON ch.id = i.chantier_id
"""

_MODIFIABLES = frozenset(
    {"titre", "date_debut", "date_fin", "client_id", "chantier_id", "devis_id", "statut", "notes"}
)


async def lister(
    s: AsyncSession, *, du: datetime | None, au: datetime | None
) -> list[RowMapping]:
    """Interventions de l'entreprise courante chevauchant [du, au], triées par date_debut."""
    conditions = ["i.entreprise_id = app_entreprise_id()"]
    params: dict[str, Any] = {}
    if du is not None:
        conditions.append("i.date_fin > :du")
        params["du"] = du
    if au is not None:
        conditions.append("i.date_debut < :au")
        params["au"] = au
    sql = (
        f"SELECT {_COLONNES} {_JOINTURES} "
        f"WHERE {' AND '.join(conditions)} "
        "ORDER BY i.date_debut ASC, i.id ASC LIMIT 500"
    )
    return list((await s.execute(text(sql), params)).mappings().all())


async def compter_jour(s: AsyncSession) -> int:
    """Interventions non annulées qui chevauchent la journée courante (Europe/Paris)."""
    sql = text(
        "SELECT count(*) FROM intervention i "
        "WHERE i.entreprise_id = app_entreprise_id() "
        "AND i.statut <> 'ANNULEE' "
        "AND i.date_debut < ((date_trunc('day', now() AT TIME ZONE 'Europe/Paris') "
        "+ interval '1 day') AT TIME ZONE 'Europe/Paris') "
        "AND i.date_fin > (date_trunc('day', now() AT TIME ZONE 'Europe/Paris') "
        "AT TIME ZONE 'Europe/Paris')"
    )
    return int((await s.execute(sql)).scalar_one())


async def lire(s: AsyncSession, intervention_id: UUID) -> RowMapping | None:
    sql = text(f"SELECT {_COLONNES} {_JOINTURES} WHERE i.id = :id")
    return (await s.execute(sql, {"id": intervention_id})).mappings().first()


async def creer(s: AsyncSession, champs: Mapping[str, Any]) -> UUID:
    sql = text(
        "INSERT INTO intervention "
        "(entreprise_id, client_id, chantier_id, devis_id, titre, date_debut, date_fin, "
        "statut, notes) "
        "VALUES (app_entreprise_id(), :client_id, :chantier_id, :devis_id, :titre, "
        ":date_debut, :date_fin, :statut, :notes) RETURNING id"
    )
    resultat: UUID = (await s.execute(sql, champs)).scalar_one()
    return resultat


async def modifier(
    s: AsyncSession, intervention_id: UUID, champs: Mapping[str, Any]
) -> bool:
    valides = {k: v for k, v in champs.items() if k in _MODIFIABLES}
    if not valides:
        return True
    clauses = ", ".join(f"{col} = :{col}" for col in sorted(valides))
    sql = text(
        f"UPDATE intervention SET {clauses}, updated_at = now() WHERE id = :_id RETURNING id"
    )
    res = await s.execute(sql, {**valides, "_id": intervention_id})
    return res.first() is not None


async def supprimer(s: AsyncSession, intervention_id: UUID) -> bool:
    res = await s.execute(
        text("DELETE FROM intervention WHERE id = :id RETURNING id"), {"id": intervention_id}
    )
    return res.first() is not None
