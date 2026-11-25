from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.core.database import backoffice_transaction, dispose_engines


@pytest.fixture(scope="session", autouse=True)
async def _dispose_engines_en_fin_de_session() -> AsyncIterator[None]:
    yield
    await dispose_engines()


@dataclass(frozen=True)
class DeuxEntreprises:
    entreprise_a: UUID
    client_a: UUID
    entreprise_b: UUID
    client_b: UUID


async def _supprimer_entreprises(*entreprise_ids: UUID) -> None:
    """Nettoyage idempotent (backoffice_user : politique backoffice_access USING (true)).

    Supprime aussi toute ligne `client` qu'un test aurait pu créer à tort dans A ou B.
    """
    ids = [str(e) for e in entreprise_ids]
    async with backoffice_transaction() as s:
        await s.execute(
            text("DELETE FROM client WHERE entreprise_id = ANY(CAST(:ids AS uuid[]))"),
            {"ids": ids},
        )
        await s.execute(
            text("DELETE FROM entreprise WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": ids}
        )


@pytest.fixture
async def deux_entreprises() -> AsyncIterator[DeuxEntreprises]:
    """Entreprises A et B avec un client chacune, créées sous backoffice_user.

    Les UUID sont générés côté Python AVANT tout INSERT, et l'insertion comme le test
    sont dans un try/finally : le nettoyage s'exécute systématiquement, que l'échec
    survienne pendant la création des données ou pendant le test.
    """
    data = DeuxEntreprises(
        entreprise_a=uuid4(), client_a=uuid4(), entreprise_b=uuid4(), client_b=uuid4()
    )
    try:
        async with backoffice_transaction() as s:
            for ent, cli, nom in (
                (data.entreprise_a, data.client_a, "A"),
                (data.entreprise_b, data.client_b, "B"),
            ):
                await s.execute(
                    text("INSERT INTO entreprise (id, nom_commercial) VALUES (:id, :nom)"),
                    {"id": ent, "nom": f"Test RLS Entreprise {nom}"},
                )
                await s.execute(
                    text(
                        "INSERT INTO client (id, entreprise_id, nom_ou_raison_sociale, "
                        "type_client) VALUES (:id, :ent, :nom, 'PARTICULIER')"
                    ),
                    {"id": cli, "ent": ent, "nom": f"Client de {nom}"},
                )
        yield data
    finally:
        await _supprimer_entreprises(data.entreprise_a, data.entreprise_b)
