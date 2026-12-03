"""Recherche insensible à la casse et aux accents (migration 0007, DEC-038, prérequis de M2).

Prestations (m3), clients (m4) et devis (m5) : la colonne et la saisie passent par la même
fonction SQL `normaliser_recherche`, couverte par les index trigrammes.
"""

from typing import Any

import asyncpg
import pytest
from httpx import AsyncClient

from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.outils_migrations import alembic, dsn_asyncpg
from tests.test_m1_auth import Compte
from tests.test_m5_devis import _client, _compte_pret, _devis, _ok


@pytest.fixture
async def compte(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_pret(client, outbox, registre)


async def _prestation(client: AsyncClient, compte: Compte, designation: str) -> None:
    corps = {"designation": designation, "type_ligne": "MAIN_OEUVRE", "unite": "HEURE"}
    await _ok(await client.post("/prestations", json=corps, headers=compte.auth), 201)


async def _noms(client: AsyncClient, compte: Compte, route: str, q: str, cle: str) -> list[str]:
    resp = await client.get(route, params={"q": q}, headers=compte.auth)
    assert resp.status_code == 200, resp.text
    lignes: list[dict[str, Any]] = resp.json()
    return sorted(str(ligne[cle]) for ligne in lignes)


async def test_prestations_sans_accents_ni_casse(client: AsyncClient, compte: Compte) -> None:
    designations = ("Électricité générale", "Main-d’œuvre carrelage", "Façade enduit", "Plomberie")
    for designation in designations:
        await _prestation(client, compte, designation)

    def cherche(q: str) -> Any:
        return _noms(client, compte, "/prestations", q, "designation")

    assert await cherche("electricite") == ["Électricité générale"]
    assert await cherche("ÉLECTRICITÉ GÉNÉ") == ["Électricité générale"]
    assert await cherche("oeuvre") == ["Main-d’œuvre carrelage"]
    assert await cherche("main-d'oeuvre") == ["Main-d’œuvre carrelage"]  # apostrophe droite
    assert await cherche("main-d’œuvre") == ["Main-d’œuvre carrelage"]
    assert await cherche("facade") == ["Façade enduit"]
    assert await cherche("FAÇADE") == ["Façade enduit"]
    # Les jokers restent du texte : « % » et « _ » ne correspondent qu'à eux-mêmes.
    assert await cherche("%") == []
    assert await cherche("_") == []


async def test_clients_et_devis_sans_accents(client: AsyncClient, compte: Compte) -> None:
    helene = await _client(client, compte, nom_ou_raison_sociale="Hélène Dupré")
    await _client(client, compte, nom_ou_raison_sociale="Jean Martin")
    assert await _noms(client, compte, "/clients", "helene dupre", "nom_ou_raison_sociale") == [
        "Hélène Dupré"
    ]
    assert await _noms(client, compte, "/clients", "DUPRÉ", "nom_ou_raison_sociale") == [
        "Hélène Dupré"
    ]

    await _devis(client, compte, client_id=helene["id"], objet="Rénovation salle d’eau")
    assert await _noms(client, compte, "/devis", "renovation", "objet") == [
        "Rénovation salle d’eau"
    ]
    assert await _noms(client, compte, "/devis", "salle d'eau", "objet") == [
        "Rénovation salle d’eau"
    ]
    assert await _noms(client, compte, "/devis", "helene", "client_nom") == ["Hélène Dupré"]


_ETAT = """
SELECT
  (SELECT array_agg(indexdef ORDER BY indexname) FROM pg_indexes
    WHERE indexname IN ('ix_client_nom_trgm', 'ix_dossier_numero_trgm', 'ix_catalogue_desig_trgm'))
    AS index,
  to_regprocedure('normaliser_recherche(text)') IS NOT NULL AS fonction
"""


async def _etat(url_owner: str) -> asyncpg.Record:
    conn = await asyncpg.connect(dsn_asyncpg(url_owner))
    try:
        etat = await conn.fetchrow(_ETAT)
        if etat is not None and etat["fonction"]:
            assert (
                await conn.fetchval(
                    "SELECT normaliser_recherche('ÉLECTRICITÉ, Œuvre, Ægir, Straße, d’œuvre')"
                )
                == "electricite, oeuvre, aegir, strasse, d'oeuvre"
            )
            volatilite = await conn.fetchval(
                "SELECT provolatile::text FROM pg_proc WHERE proname = 'normaliser_recherche'"
            )
            assert volatilite == "i"  # IMMUTABLE : indexable
    finally:
        await conn.close()
    assert etat is not None
    return etat


async def test_migration_0007_aller_retour(base_jetable: str) -> None:
    await alembic(base_jetable, "upgrade", "0006")
    avant = await _etat(base_jetable)
    assert avant["fonction"] is False
    assert all("lower(" in definition for definition in avant["index"])

    await alembic(base_jetable, "upgrade", "0007")
    apres = await _etat(base_jetable)
    assert apres["fonction"] is True
    assert len(apres["index"]) == 3
    assert all("normaliser_recherche(" in definition for definition in apres["index"])
    assert all("gin_trgm_ops" in definition for definition in apres["index"])

    await alembic(base_jetable, "downgrade", "0006")
    retour = await _etat(base_jetable)
    assert retour["fonction"] is False
    assert retour["index"] == avant["index"], "doit revenir aux index du MPD"
