"""Accès SQL du module m4_clients (rôle app_user, FORCE RLS).

Seules les tables `client` et `chantier` sont écrites ici. L'entreprise courante vient du
contexte transactionnel (`app_entreprise_id()`), jamais d'un paramètre de requête.
"""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.recherche import LIMITE_LISTE, motif_contient
from app.modules.m4_clients.schemas import ChantierOut, ClientOut

_COLONNES_CLIENT = ", ".join(ClientOut.model_fields)
_COLONNES_CHANTIER = ", ".join(ChantierOut.model_fields)
_CLIENT_MODIFIABLES = frozenset(
    {
        "nom_ou_raison_sociale",
        "type_client",
        "siret",
        "email",
        "telephone",
        "adresse_facturation",
        "actif",
    }
)
_CHANTIER_MODIFIABLES = frozenset({"libelle", "adresse_chantier", "notes_acces", "actif"})


def _affectations(champs: Mapping[str, Any], autorises: frozenset[str]) -> str:
    """Clause SET d'un UPDATE partiel ; noms de colonnes contrôlés par liste blanche."""
    inconnus = set(champs) - autorises
    if inconnus or not champs:
        raise ValueError(f"Colonnes non modifiables ou absentes : {sorted(inconnus)}")
    return ", ".join(f"{c} = :{c}" for c in champs)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


async def compter_clients(s: AsyncSession) -> int:
    """Clients actifs de l'entreprise (sans plafond, contrairement à la liste)."""
    sql = text("SELECT count(*) FROM client WHERE entreprise_id = app_entreprise_id() AND actif")
    return int((await s.execute(sql)).scalar_one())


async def lister_clients(
    s: AsyncSession, *, q: str | None, type_client: str | None, inclure_inactifs: bool
) -> list[RowMapping]:
    conditions = ["entreprise_id = app_entreprise_id()"]
    params: dict[str, Any] = {"limite": LIMITE_LISTE}
    if not inclure_inactifs:
        conditions.append("actif")
    if type_client:
        conditions.append("type_client = :type_client")
        params["type_client"] = type_client
    if q:
        conditions.append(
            "normaliser_recherche(nom_ou_raison_sociale) "
            "LIKE normaliser_recherche(:motif) ESCAPE '\\'"
        )
        params["motif"] = motif_contient(q)
    sql = (
        f"SELECT {_COLONNES_CLIENT} FROM client WHERE {' AND '.join(conditions)} "
        "ORDER BY lower(nom_ou_raison_sociale), id LIMIT :limite"
    )
    return list((await s.execute(text(sql), params)).mappings().all())


async def lire_client(s: AsyncSession, client_id: UUID) -> RowMapping | None:
    sql = text(f"SELECT {_COLONNES_CLIENT} FROM client WHERE id = :id")
    return (await s.execute(sql, {"id": client_id})).mappings().first()


async def creer_client(s: AsyncSession, champs: Mapping[str, Any]) -> RowMapping:
    sql = text(
        "INSERT INTO client (entreprise_id, nom_ou_raison_sociale, type_client, siret, email, "
        "telephone, adresse_facturation) VALUES (app_entreprise_id(), :nom_ou_raison_sociale, "
        ":type_client, :siret, :email, :telephone, :adresse_facturation) "
        f"RETURNING {_COLONNES_CLIENT}"
    )
    return (await s.execute(sql, dict(champs))).mappings().one()


async def modifier_client(
    s: AsyncSession, client_id: UUID, champs: Mapping[str, Any]
) -> RowMapping | None:
    sql = text(
        f"UPDATE client SET {_affectations(champs, _CLIENT_MODIFIABLES)} WHERE id = :_id "
        f"RETURNING {_COLONNES_CLIENT}"
    )
    return (await s.execute(sql, {**champs, "_id": client_id})).mappings().first()


# ---------------------------------------------------------------------------
# Chantier
# ---------------------------------------------------------------------------


async def lister_chantiers_actifs(s: AsyncSession, client_id: UUID) -> list[RowMapping]:
    sql = text(
        f"SELECT {_COLONNES_CHANTIER} FROM chantier WHERE client_id = :c AND actif "
        "ORDER BY created_at, id"
    )
    return list((await s.execute(sql, {"c": client_id})).mappings().all())


async def lire_chantier(s: AsyncSession, chantier_id: UUID) -> RowMapping | None:
    sql = text(f"SELECT {_COLONNES_CHANTIER} FROM chantier WHERE id = :id")
    return (await s.execute(sql, {"id": chantier_id})).mappings().first()


async def creer_chantier(s: AsyncSession, client_id: UUID, champs: Mapping[str, Any]) -> RowMapping:
    """La clé étrangère (client_id, entreprise_id) refuse un client d'une autre entreprise."""
    sql = text(
        "INSERT INTO chantier (entreprise_id, client_id, libelle, adresse_chantier, notes_acces) "
        "VALUES (app_entreprise_id(), :client_id, :libelle, :adresse_chantier, :notes_acces) "
        f"RETURNING {_COLONNES_CHANTIER}"
    )
    return (await s.execute(sql, {**champs, "client_id": client_id})).mappings().one()


async def modifier_chantier(
    s: AsyncSession, chantier_id: UUID, champs: Mapping[str, Any]
) -> RowMapping | None:
    sql = text(
        f"UPDATE chantier SET {_affectations(champs, _CHANTIER_MODIFIABLES)} WHERE id = :_id "
        f"RETURNING {_COLONNES_CHANTIER}"
    )
    return (await s.execute(sql, {**champs, "_id": chantier_id})).mappings().first()


# ---------------------------------------------------------------------------
# Notes internes d'un devis (`piece_jointe_note`, type NOTE : jamais imprimées)
# ---------------------------------------------------------------------------


async def ajouter_note_devis(s: AsyncSession, devis_id: UUID, texte: str) -> None:
    await s.execute(
        text(
            "INSERT INTO piece_jointe_note (entreprise_id, devis_id, type_element, texte_note) "
            "VALUES (app_entreprise_id(), :devis, 'NOTE', :texte)"
        ),
        {"devis": devis_id, "texte": texte},
    )


async def notes_devis(s: AsyncSession, devis_id: UUID) -> list[RowMapping]:
    sql = text(
        "SELECT id, texte_note, created_at FROM piece_jointe_note "
        "WHERE devis_id = :devis AND type_element = 'NOTE' ORDER BY created_at, id"
    )
    return list((await s.execute(sql, {"devis": devis_id})).mappings().all())
