"""Accès SQL du module m4_clients (rôle app_user, FORCE RLS).

Seules les tables `client`, `chantier` et `piece_jointe_note` sont écrites ici. L'entreprise
courante vient du contexte transactionnel (`app_entreprise_id()`), jamais d'un paramètre de
requête.
"""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.recherche import LIMITE_LISTE, motif_contient
from app.modules.m4_clients.schemas import ChantierOut

_COLONNES_CLIENT = (
    "id, nom_ou_raison_sociale, type_client, siret, email, telephone, "
    "adresse_facturation, actif, created_at"
)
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
    s: AsyncSession,
    *,
    q: str | None,
    type_client: str | None,
    inclure_inactifs: bool,
    ids: Sequence[UUID] | None = None,
    decalage: int = 0,
) -> list[RowMapping]:
    if ids is not None and not ids:
        return []
    conditions = ["entreprise_id = app_entreprise_id()"]
    params: dict[str, Any] = {"limite": LIMITE_LISTE, "decalage": decalage}
    if not inclure_inactifs:
        conditions.append("actif")
    if type_client:
        conditions.append("type_client = :type_client")
        params["type_client"] = type_client
    if ids is not None:
        conditions.append("id = ANY(CAST(:ids AS uuid[]))")
        params["ids"] = [str(i) for i in ids]
    if q:
        conditions.append(
            "normaliser_recherche(nom_ou_raison_sociale) "
            "LIKE normaliser_recherche(:motif) ESCAPE '\\'"
        )
        params["motif"] = motif_contient(q)
    sql = (
        f"SELECT {_COLONNES_CLIENT} FROM client WHERE {' AND '.join(conditions)} "
        "ORDER BY lower(nom_ou_raison_sociale), id LIMIT :limite OFFSET :decalage"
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
# Photos et notes du dossier client / chantier (`piece_jointe_note`, US-35)
# ---------------------------------------------------------------------------

_SELECT_PIECE = """
  SELECT p.id, p.type_element, p.client_id, p.chantier_id,
         ch.libelle AS chantier_libelle, p.fichier_url, p.texte_note,
         p.taille_octets, p.created_at
  FROM piece_jointe_note p
  LEFT JOIN chantier ch ON ch.id = p.chantier_id
"""


async def lister_pieces_dossier(s: AsyncSession, client_id: UUID) -> list[RowMapping]:
    """Photos et notes rattachées au client ou à l'un de ses chantiers, plus récentes d'abord."""
    sql = text(
        f"{_SELECT_PIECE} "
        "WHERE p.entreprise_id = app_entreprise_id() "
        "AND (p.client_id = :cid OR ch.client_id = :cid) "
        "ORDER BY p.created_at DESC, p.id DESC LIMIT 200"
    )
    return list((await s.execute(sql, {"cid": client_id})).mappings().all())


async def compter_photos_dossier(s: AsyncSession, client_id: UUID) -> int:
    sql = text(
        "SELECT count(*) FROM piece_jointe_note p "
        "LEFT JOIN chantier ch ON ch.id = p.chantier_id "
        "WHERE p.entreprise_id = app_entreprise_id() "
        "AND p.type_element = 'PHOTO' "
        "AND (p.client_id = :cid OR ch.client_id = :cid)"
    )
    return int((await s.execute(sql, {"cid": client_id})).scalar_one())


async def lire_piece(s: AsyncSession, piece_id: UUID) -> RowMapping | None:
    sql = text(f"{_SELECT_PIECE} WHERE p.id = :id")
    return (await s.execute(sql, {"id": piece_id})).mappings().first()


async def inserer_note_dossier(
    s: AsyncSession,
    *,
    client_id: UUID | None,
    chantier_id: UUID | None,
    texte_note: str,
) -> UUID:
    identifiant = (
        await s.execute(
            text(
                "INSERT INTO piece_jointe_note "
                "(entreprise_id, client_id, chantier_id, type_element, texte_note) "
                "VALUES (app_entreprise_id(), :client_id, :chantier_id, 'NOTE', :texte) "
                "RETURNING id"
            ),
            {"client_id": client_id, "chantier_id": chantier_id, "texte": texte_note},
        )
    ).scalar_one()
    if not isinstance(identifiant, UUID):
        raise TypeError("UUID attendu")
    return identifiant


async def inserer_photo_dossier(
    s: AsyncSession,
    *,
    client_id: UUID | None,
    chantier_id: UUID | None,
    fichier_url: str,
    taille_octets: int,
) -> UUID:
    identifiant = (
        await s.execute(
            text(
                "INSERT INTO piece_jointe_note "
                "(entreprise_id, client_id, chantier_id, type_element, fichier_url, taille_octets) "
                "VALUES (app_entreprise_id(), :client_id, :chantier_id, 'PHOTO', :url, :taille) "
                "RETURNING id"
            ),
            {
                "client_id": client_id,
                "chantier_id": chantier_id,
                "url": fichier_url,
                "taille": taille_octets,
            },
        )
    ).scalar_one()
    if not isinstance(identifiant, UUID):
        raise TypeError("UUID attendu")
    return identifiant


async def supprimer_piece_dossier(s: AsyncSession, piece_id: UUID) -> RowMapping | None:
    """Supprime une photo ou note de client/chantier (jamais une note interne de devis)."""
    return (
        (
            await s.execute(
                text(
                    "DELETE FROM piece_jointe_note "
                    "WHERE id = :id AND (client_id IS NOT NULL OR chantier_id IS NOT NULL) "
                    "RETURNING id, type_element, fichier_url"
                ),
                {"id": piece_id},
            )
        )
        .mappings()
        .first()
    )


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
