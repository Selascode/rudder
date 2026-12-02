"""Accès SQL du module m3_catalogue (rôle app_user, FORCE RLS).

Seule la table `prestation_catalogue` est écrite ici. L'entreprise courante vient du
contexte transactionnel (`app_entreprise_id()`), jamais d'un paramètre de requête.
"""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m3_catalogue.schemas import PrestationOut

_COLONNES = ", ".join(PrestationOut.model_fields)
_MODIFIABLES = frozenset(
    {"designation", "type_ligne", "unite", "prix_unitaire_ht", "prix_a_confirmer", "actif"}
)
LIMITE_LISTE = 200


def motif_contient(q: str) -> str:
    """Motif LIKE « contient » avec %, _ et \\ échappés (la saisie reste du texte)."""
    echappe = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{echappe}%"


async def lister(s: AsyncSession, *, q: str | None, inclure_inactives: bool) -> list[RowMapping]:
    conditions = ["entreprise_id = app_entreprise_id()"]
    params: dict[str, Any] = {"limite": LIMITE_LISTE}
    if not inclure_inactives:
        conditions.append("actif")
    if q:
        conditions.append("lower(designation) LIKE lower(:motif) ESCAPE '\\'")
        params["motif"] = motif_contient(q)
    sql = (
        f"SELECT {_COLONNES} FROM prestation_catalogue WHERE {' AND '.join(conditions)} "
        "ORDER BY lower(designation), id LIMIT :limite"
    )
    return list((await s.execute(text(sql), params)).mappings().all())


async def lire(s: AsyncSession, prestation_id: UUID) -> RowMapping | None:
    return (
        (
            await s.execute(
                text(f"SELECT {_COLONNES} FROM prestation_catalogue WHERE id = :id"),
                {"id": prestation_id},
            )
        )
        .mappings()
        .first()
    )


async def creer(s: AsyncSession, champs: Mapping[str, Any]) -> RowMapping:
    return (
        (
            await s.execute(
                text(
                    "INSERT INTO prestation_catalogue (entreprise_id, designation, type_ligne, "
                    "unite, prix_unitaire_ht, prix_a_confirmer) VALUES (app_entreprise_id(), "
                    ":designation, :type_ligne, :unite, :prix_unitaire_ht, :prix_a_confirmer) "
                    f"RETURNING {_COLONNES}"
                ),
                dict(champs),
            )
        )
        .mappings()
        .one()
    )


async def modifier(
    s: AsyncSession, prestation_id: UUID, champs: Mapping[str, Any]
) -> RowMapping | None:
    """UPDATE partiel ; noms de colonnes contrôlés par liste blanche, valeurs en paramètres."""
    inconnus = set(champs) - _MODIFIABLES
    if inconnus or not champs:
        raise ValueError(f"Colonnes non modifiables ou absentes : {sorted(inconnus)}")
    affectations = ", ".join(f"{c} = :{c}" for c in champs)
    return (
        (
            await s.execute(
                text(
                    f"UPDATE prestation_catalogue SET {affectations} WHERE id = :_id "
                    f"RETURNING {_COLONNES}"
                ),
                {**champs, "_id": prestation_id},
            )
        )
        .mappings()
        .first()
    )
