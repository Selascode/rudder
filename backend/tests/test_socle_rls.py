"""Socle : santé de l'API et isolation multi-tenant FORCE RLS (RG_06).

Nécessite la base Docker locale migrée (`alembic upgrade head`).
"""

from typing import Any, cast

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import CursorResult, text
from sqlalchemy.exc import DBAPIError

from app.core.database import (
    DbRole,
    backoffice_transaction,
    get_engine,
    get_sessionmaker,
    tenant_transaction,
)
from app.main import app
from tests.conftest import DeuxEntreprises

INSUFFICIENT_PRIVILEGE = "42501"

# Tables métier sous FORCE RLS lisibles par app_user (cf. MPD §5 et §6.1).
TABLES_RLS_LISIBLES = (
    "entreprise",
    "utilisateur",
    "consentement_utilisateur",
    "client",
    "chantier",
    "prestation_catalogue",
    "alias_prestation",
    "demande_source",
    "enregistrement_vocal",
    "saisie_ecrite",
    "signalement_ia",
    "dossier_devis",
    "compteur_numerotation",
    "devis",
    "devis_total_tva",
    "ligne_devis",
    "lien_partage_devis",
    "envoi_devis",
    "piece_jointe_note",
    "journal_audit",
)
# Tables totalement révoquées pour app_user (REVOKE ALL).
TABLES_INTERDITES = ("jeton_authentification", "journal_administration")


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


# ---------------------------------------------------------------------------
# a) Santé
# ---------------------------------------------------------------------------


async def test_health_retourne_200() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


# ---------------------------------------------------------------------------
# Pré-requis : app_user ne contourne pas la RLS
# ---------------------------------------------------------------------------


async def test_app_user_ni_superuser_ni_bypassrls(deux_entreprises: DeuxEntreprises) -> None:
    async with tenant_transaction(deux_entreprises.entreprise_a) as s:
        row = (
            await s.execute(
                text(
                    "SELECT current_user, rolsuper, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
        ).one()
    assert tuple(row) == ("app_user", False, False)


# ---------------------------------------------------------------------------
# b) Contexte A : impossible de lire ou modifier les données de B
# ---------------------------------------------------------------------------


async def test_contexte_a_ne_lit_que_a(deux_entreprises: DeuxEntreprises) -> None:
    d = deux_entreprises
    async with tenant_transaction(d.entreprise_a) as s:
        clients = (
            (
                await s.execute(
                    text("SELECT id FROM client WHERE id IN (:a, :b)"),
                    {"a": d.client_a, "b": d.client_b},
                )
            )
            .scalars()
            .all()
        )
        entreprises = (await s.execute(text("SELECT id FROM entreprise"))).scalars().all()
        clients_b_cibles = (
            await s.execute(
                text("SELECT count(*) FROM client WHERE entreprise_id = :b"),
                {"b": d.entreprise_b},
            )
        ).scalar_one()

    assert clients == [d.client_a]
    assert entreprises == [d.entreprise_a]
    assert clients_b_cibles == 0


async def test_contexte_a_ne_peut_pas_modifier_b(deux_entreprises: DeuxEntreprises) -> None:
    d = deux_entreprises
    async with tenant_transaction(d.entreprise_a) as s:
        maj_client = cast(
            CursorResult[Any],
            await s.execute(
                text("UPDATE client SET nom_ou_raison_sociale = 'PIRATE' WHERE id = :b"),
                {"b": d.client_b},
            ),
        )
        maj_entreprise = cast(
            CursorResult[Any],
            await s.execute(
                text("UPDATE entreprise SET nom_commercial = 'PIRATE' WHERE id = :b"),
                {"b": d.entreprise_b},
            ),
        )
    assert maj_client.rowcount == 0
    assert maj_entreprise.rowcount == 0

    async with backoffice_transaction() as s:
        nom_client_b = (
            await s.execute(
                text("SELECT nom_ou_raison_sociale FROM client WHERE id = :b"),
                {"b": d.client_b},
            )
        ).scalar_one()
        nom_entreprise_b = (
            await s.execute(
                text("SELECT nom_commercial FROM entreprise WHERE id = :b"),
                {"b": d.entreprise_b},
            )
        ).scalar_one()
    assert nom_client_b == "Client de B"
    assert nom_entreprise_b == "Test RLS Entreprise B"


async def test_contexte_a_ne_peut_pas_inserer_chez_b(deux_entreprises: DeuxEntreprises) -> None:
    d = deux_entreprises
    with pytest.raises(DBAPIError) as exc_info:
        async with tenant_transaction(d.entreprise_a) as s:
            await s.execute(
                text(
                    "INSERT INTO client (entreprise_id, nom_ou_raison_sociale, type_client) "
                    "VALUES (:b, 'Intrus', 'PARTICULIER')"
                ),
                {"b": d.entreprise_b},
            )
    assert _sqlstate(exc_info.value) == INSUFFICIENT_PRIVILEGE
    assert "row-level security" in str(exc_info.value)


async def test_contexte_a_ne_peut_pas_transferer_vers_b(deux_entreprises: DeuxEntreprises) -> None:
    d = deux_entreprises
    with pytest.raises(DBAPIError) as exc_info:
        async with tenant_transaction(d.entreprise_a) as s:
            await s.execute(
                text("UPDATE client SET entreprise_id = :b WHERE id = :a"),
                {"a": d.client_a, "b": d.entreprise_b},
            )
    assert _sqlstate(exc_info.value) == INSUFFICIENT_PRIVILEGE
    assert "row-level security" in str(exc_info.value)


# ---------------------------------------------------------------------------
# c) Sans contexte tenant : aucune ligne métier visible
# ---------------------------------------------------------------------------


async def test_sans_contexte_aucune_ligne_visible(deux_entreprises: DeuxEntreprises) -> None:
    # Les données existent bel et bien (vu par le back-office)...
    async with backoffice_transaction() as s:
        nb_reel = (
            await s.execute(
                text("SELECT count(*) FROM client WHERE entreprise_id IN (:a, :b)"),
                {"a": deux_entreprises.entreprise_a, "b": deux_entreprises.entreprise_b},
            )
        ).scalar_one()
    assert nb_reel == 2

    # ... mais app_user sans set_config ne voit rien, sur aucune table métier.
    async with get_sessionmaker(DbRole.APP)() as s, s.begin():
        assert (await s.execute(text("SELECT app_entreprise_id()"))).scalar_one() is None
        for table in TABLES_RLS_LISIBLES:
            nb = (await s.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
            assert nb == 0, f"{table} : {nb} ligne(s) visible(s) sans contexte tenant"


@pytest.mark.parametrize("table", TABLES_INTERDITES)
async def test_sans_contexte_tables_revoquees(
    deux_entreprises: DeuxEntreprises, table: str
) -> None:
    with pytest.raises(DBAPIError) as exc_info:
        async with get_sessionmaker(DbRole.APP)() as s, s.begin():
            await s.execute(text(f"SELECT count(*) FROM {table}"))
    assert _sqlstate(exc_info.value) == INSUFFICIENT_PRIVILEGE
    assert "permission denied" in str(exc_info.value)


async def test_contexte_ne_persiste_pas_apres_commit(deux_entreprises: DeuxEntreprises) -> None:
    """set_config(..., true) : la connexion rendue au pool ne garde aucun tenant."""
    d = deux_entreprises
    async with get_engine(DbRole.APP).connect() as conn:
        async with conn.begin():
            await conn.execute(
                text("SELECT set_config('app.entreprise_id', :e, true)"),
                {"e": str(d.entreprise_a)},
            )
            visibles = (await conn.execute(text("SELECT count(*) FROM client"))).scalar_one()
            assert visibles == 1

        # Même connexion physique, nouvelle transaction : plus aucun contexte.
        async with conn.begin():
            assert (await conn.execute(text("SELECT app_entreprise_id()"))).scalar_one() is None
            visibles = (await conn.execute(text("SELECT count(*) FROM client"))).scalar_one()
            assert visibles == 0
