"""Accès SQL du module m3_catalogue (rôle app_user ou backoffice_user, FORCE RLS).

Seules les tables `prestation_catalogue` et `alias_prestation` sont écrites ici. L'entreprise
courante vient du contexte transactionnel (`app_entreprise_id()`), jamais d'un paramètre de
requête.
"""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.recherche import LIMITE_LISTE, motif_contient

_COLONNES_PRESTATION = (
    "p.id, p.designation, p.type_ligne, p.unite, p.prix_unitaire_ht, "
    "p.prix_a_confirmer, p.metier, p.actif, p.created_at"
)
_SELECT_AVEC_ALIAS = (
    f"SELECT {_COLONNES_PRESTATION}, "
    "COALESCE(array_agg(a.terme_alias ORDER BY lower(a.terme_alias), a.terme_alias) "
    "FILTER (WHERE a.id IS NOT NULL), ARRAY[]::text[]) AS alias "
    "FROM prestation_catalogue p "
    "LEFT JOIN alias_prestation a ON a.prestation_id = p.id"
)
_MODIFIABLES = frozenset(
    {
        "designation",
        "type_ligne",
        "unite",
        "prix_unitaire_ht",
        "prix_a_confirmer",
        "metier",
        "actif",
    }
)


async def compter_actives(s: AsyncSession) -> tuple[int, dict[str, int]]:
    """Total des prestations actives et répartition par métier, sans plafond à 200 (E16)."""
    total = int(
        (
            await s.execute(
                text(
                    "SELECT count(*) FROM prestation_catalogue "
                    "WHERE entreprise_id = app_entreprise_id() AND actif"
                )
            )
        ).scalar_one()
    )
    lignes = (
        (
            await s.execute(
                text(
                    "SELECT metier, count(*)::int AS total FROM prestation_catalogue "
                    "WHERE entreprise_id = app_entreprise_id() AND actif AND metier IS NOT NULL "
                    "GROUP BY metier"
                )
            )
        )
        .mappings()
        .all()
    )
    return total, {str(lg["metier"]): int(lg["total"]) for lg in lignes}


async def lister(
    s: AsyncSession,
    *,
    q: str | None,
    inclure_inactives: bool,
    actif: bool | None = None,
    metier: str | None = None,
    decalage: int = 0,
) -> list[RowMapping]:
    conditions = ["p.entreprise_id = app_entreprise_id()"]
    params: dict[str, Any] = {"limite": LIMITE_LISTE, "decalage": decalage}
    if actif is not None:
        conditions.append("p.actif = :actif")
        params["actif"] = actif
    elif not inclure_inactives:
        conditions.append("p.actif")
    if metier is not None:
        conditions.append("p.metier = :metier")
        params["metier"] = metier
    if q:
        conditions.append(
            "(normaliser_recherche(p.designation) LIKE normaliser_recherche(:motif) ESCAPE '\\' "
            "OR EXISTS (SELECT 1 FROM alias_prestation a2 "
            "WHERE a2.prestation_id = p.id "
            "AND normaliser_recherche(a2.terme_alias) "
            "LIKE normaliser_recherche(:motif) ESCAPE '\\'))"
        )
        params["motif"] = motif_contient(q)
    sql = (
        f"{_SELECT_AVEC_ALIAS} WHERE {' AND '.join(conditions)} "
        "GROUP BY p.id ORDER BY lower(p.designation), p.id LIMIT :limite OFFSET :decalage"
    )
    return list((await s.execute(text(sql), params)).mappings().all())


async def lire(s: AsyncSession, prestation_id: UUID) -> RowMapping | None:
    return (
        (
            await s.execute(
                text(f"{_SELECT_AVEC_ALIAS} WHERE p.id = :id GROUP BY p.id"),
                {"id": prestation_id},
            )
        )
        .mappings()
        .first()
    )


async def creer(s: AsyncSession, champs: Mapping[str, Any]) -> UUID:
    identifiant = (
        await s.execute(
            text(
                "INSERT INTO prestation_catalogue (entreprise_id, designation, type_ligne, "
                "unite, prix_unitaire_ht, prix_a_confirmer, metier) VALUES "
                "(app_entreprise_id(), :designation, :type_ligne, :unite, "
                ":prix_unitaire_ht, :prix_a_confirmer, :metier) "
                "RETURNING id"
            ),
            dict(champs),
        )
    ).scalar_one()
    if not isinstance(identifiant, UUID):
        raise TypeError("UUID attendu")
    return identifiant


async def modifier(
    s: AsyncSession, prestation_id: UUID, champs: Mapping[str, Any]
) -> UUID | None:
    """UPDATE partiel ; noms de colonnes contrôlés par liste blanche, valeurs en paramètres."""
    inconnus = set(champs) - _MODIFIABLES
    if inconnus or not champs:
        raise ValueError(f"Colonnes non modifiables ou absentes : {sorted(inconnus)}")
    affectations = ", ".join(f"{c} = :{c}" for c in champs)
    identifiant = (
        await s.execute(
            text(
                f"UPDATE prestation_catalogue SET {affectations} WHERE id = :_id "
                "RETURNING id"
            ),
            {**champs, "_id": prestation_id},
        )
    ).scalar_one_or_none()
    return identifiant if isinstance(identifiant, UUID) else None


async def remplacer_alias(
    s: AsyncSession, prestation_id: UUID, termes: Sequence[str]
) -> None:
    """Remplace les alias vocaux d'une prestation (US-27).

    L'unicité `(entreprise_id, lower(btrim(terme_alias)))` (`uq_alias_terme`) est garantie par
    la base : un alias déjà porté par une autre prestation de l'entreprise lève IntegrityError.
    """
    await s.execute(
        text("DELETE FROM alias_prestation WHERE prestation_id = :pid"),
        {"pid": prestation_id},
    )
    for terme in termes:
        await s.execute(
            text(
                "INSERT INTO alias_prestation (entreprise_id, prestation_id, terme_alias) "
                "VALUES (app_entreprise_id(), :pid, :terme)"
            ),
            {"pid": prestation_id, "terme": terme},
        )


async def inserer_prestation_metier(
    s: AsyncSession,
    *,
    designation: str,
    type_ligne: str,
    unite: str,
    metier: str,
    alias: Sequence[str],
) -> bool:
    """Insère une prestation issue d'un catalogue type (US-26, RG_02 : sans prix).

    Idempotent : si une prestation active porte déjà cette désignation, ne modifie rien
    (les prix et réglages existants de l'artisan sont préservés) et rend False.
    Les alias par défaut déjà utilisés ailleurs sont ignorés silencieusement (`ON CONFLICT`).
    """
    identifiant = (
        await s.execute(
            text(
                "INSERT INTO prestation_catalogue (entreprise_id, designation, type_ligne, "
                "unite, prix_unitaire_ht, prix_a_confirmer, metier) VALUES "
                "(app_entreprise_id(), :designation, :type_ligne, :unite, NULL, true, :metier) "
                "ON CONFLICT (entreprise_id, lower(btrim(designation))) WHERE actif "
                "DO NOTHING RETURNING id"
            ),
            {
                "designation": designation,
                "type_ligne": type_ligne,
                "unite": unite,
                "metier": metier,
            },
        )
    ).scalar_one_or_none()
    if identifiant is None:
        return False
    for terme in alias:
        await s.execute(
            text(
                "INSERT INTO alias_prestation (entreprise_id, prestation_id, terme_alias) "
                "VALUES (app_entreprise_id(), :pid, :terme) "
                "ON CONFLICT (entreprise_id, lower(btrim(terme_alias))) DO NOTHING"
            ),
            {"pid": identifiant, "terme": terme},
        )
    return True


async def importer(s: AsyncSession, champs: Mapping[str, Any]) -> bool:
    """Crée la prestation, ou met à jour la prestation active de même désignation (casse et
    espaces de bord ignorés : index `uq_cat_designation_actif`). Rend True si elle est créée.

    Mise à jour : type et unité ; le prix seulement s'il est fourni (DEC-028 : une cellule
    vide ne supprime jamais un prix existant). La désignation existante est conservée.
    """
    params = {"metier": None, **champs}
    return bool(
        (
            await s.execute(
                text(
                    "INSERT INTO prestation_catalogue AS p (entreprise_id, designation, "
                    "type_ligne, unite, prix_unitaire_ht, prix_a_confirmer, metier) VALUES "
                    "(app_entreprise_id(), :designation, :type_ligne, :unite, "
                    ":prix_unitaire_ht, :prix_a_confirmer, :metier) "
                    "ON CONFLICT (entreprise_id, lower(btrim(designation))) WHERE actif "
                    "DO UPDATE SET type_ligne = EXCLUDED.type_ligne, unite = EXCLUDED.unite, "
                    "prix_unitaire_ht = COALESCE(EXCLUDED.prix_unitaire_ht, p.prix_unitaire_ht), "
                    "prix_a_confirmer = COALESCE(EXCLUDED.prix_unitaire_ht, p.prix_unitaire_ht) "
                    "IS NULL, "
                    "metier = COALESCE(EXCLUDED.metier, p.metier) "
                    # xmax = 0 : ligne insérée par cette instruction (sinon mise à jour).
                    "RETURNING (xmax = 0) AS creee"
                ),
                params,
            )
        ).scalar_one()
    )


# ---------------------------------------------------------------------------
# Contexte et rapprochement pour l'extraction IA (m2, RG_02)
# ---------------------------------------------------------------------------

# Désignations et alias des prestations actives, comparés après la même normalisation
# que la recherche (casse, accents, apostrophes) et espaces multiples réduits.
_TERME = "regexp_replace(normaliser_recherche(btrim({})), '\\s+', ' ', 'g')"
_TERMES_ACTIFS = f"""
  SELECT p.id, {_TERME.format("p.designation")} AS terme
    FROM prestation_catalogue p WHERE p.actif
  UNION
  SELECT a.prestation_id, {_TERME.format("a.terme_alias")}
    FROM alias_prestation a JOIN prestation_catalogue p ON p.id = a.prestation_id AND p.actif
"""


async def contexte_extraction(s: AsyncSession) -> list[RowMapping]:
    """Prestations actives avec leurs alias, SANS prix : l'IA n'en voit aucun (RG_02)."""
    sql = text(
        "SELECT p.designation, p.type_ligne, p.unite, "
        "COALESCE(array_agg(a.terme_alias ORDER BY a.terme_alias) "
        "FILTER (WHERE a.id IS NOT NULL), '{}') AS alias "
        "FROM prestation_catalogue p LEFT JOIN alias_prestation a ON a.prestation_id = p.id "
        "WHERE p.actif GROUP BY p.id ORDER BY lower(p.designation), p.id"
    )
    return list((await s.execute(sql)).mappings().all())


async def rapprocher(s: AsyncSession, references: list[str]) -> dict[str, UUID]:
    """Référence -> prestation active dont la désignation ou un alias est identique après
    normalisation. Une référence qui désigne plusieurs prestations n'est pas rapprochée."""
    if not references:
        return {}
    sql = text(
        f"WITH termes AS ({_TERMES_ACTIFS}) "
        "SELECT r.reference, (array_agg(DISTINCT t.id))[1] AS prestation_id "
        "FROM unnest(CAST(:refs AS text[])) AS r(reference) "
        f"JOIN termes t ON t.terme = {_TERME.format('r.reference')} "
        "GROUP BY r.reference HAVING count(DISTINCT t.id) = 1"
    )
    lignes = (await s.execute(sql, {"refs": references})).mappings().all()
    return {ligne["reference"]: ligne["prestation_id"] for ligne in lignes}
