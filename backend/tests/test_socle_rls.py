"""Socle : santé de l'API et isolation multi-tenant FORCE RLS (RG_06).

Nécessite la base Docker locale migrée (`alembic upgrade head`).
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import CursorResult, Result, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core import database
from app.core.config import get_settings
from app.core.database import (
    DbRole,
    backoffice_transaction,
    get_engine,
    get_sessionmaker,
    tenant_transaction,
)
from app.main import app
from tests.conftest import DeuxEntreprises, owner_transaction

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
    "intervention",
    "relance_devis",
    "signature_otp",
    "signature_devis",
    "facture",
    "ligne_facture",
    "facture_total_tva",
    "reglement_facture",
    "abonnement_stripe",
    "facture_abonnement",
    "journal_audit",
    "feedback_beta",
)
# Tables totalement révoquées pour app_user (REVOKE ALL).
TABLES_INTERDITES = ("jeton_authentification", "journal_administration", "stripe_webhook_event")


def _dml(resultat: Result[Any]) -> CursorResult[Any]:
    """AsyncSession.execute est typé ``Result`` ; un INSERT/UPDATE/DELETE renvoie à
    l'exécution un ``CursorResult`` (seul porteur de ``rowcount``) : vérifié, pas casté."""
    assert isinstance(resultat, CursorResult)
    return resultat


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
        maj_client = _dml(
            await s.execute(
                text("UPDATE client SET nom_ou_raison_sociale = 'PIRATE' WHERE id = :b"),
                {"b": d.client_b},
            )
        )
        maj_entreprise = _dml(
            await s.execute(
                text("UPDATE entreprise SET nom_commercial = 'PIRATE' WHERE id = :b"),
                {"b": d.entreprise_b},
            )
        )
    assert maj_client.rowcount == 0
    assert maj_entreprise.rowcount == 0

    # Vérification sous le rôle propriétaire : backoffice_user ne lit plus le nom d'un
    # client (migration 0010, DEC-046).
    async with owner_transaction() as s:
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


# ---------------------------------------------------------------------------
# b bis) Contexte A : impossible de supprimer les données de B
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Catalogues:
    prestation_a: UUID
    alias_a: UUID
    prestation_b: UUID
    alias_b: UUID


@pytest.fixture
async def catalogues(deux_entreprises: DeuxEntreprises) -> AsyncIterator[Catalogues]:
    """Une prestation et un alias par entreprise (alias_prestation : DELETE autorisé
    à app_user, sous RLS). Nettoyés avant les entreprises (ordre des fixtures)."""
    d = deux_entreprises
    cat = Catalogues(uuid4(), uuid4(), uuid4(), uuid4())
    try:
        async with backoffice_transaction() as s:
            for ent, prest, alias, nom in (
                (d.entreprise_a, cat.prestation_a, cat.alias_a, "A"),
                (d.entreprise_b, cat.prestation_b, cat.alias_b, "B"),
            ):
                await s.execute(
                    text(
                        "INSERT INTO prestation_catalogue (id, entreprise_id, designation, "
                        "type_ligne, unite, prix_unitaire_ht) "
                        "VALUES (:id, :ent, :des, 'FORFAIT', 'FORFAIT', 100)"
                    ),
                    {"id": prest, "ent": ent, "des": f"Prestation {nom}"},
                )
                await s.execute(
                    text(
                        "INSERT INTO alias_prestation (id, entreprise_id, prestation_id, "
                        "terme_alias) VALUES (:id, :ent, :prest, :terme)"
                    ),
                    {"id": alias, "ent": ent, "prest": prest, "terme": f"alias {nom}"},
                )
        yield cat
    finally:
        async with backoffice_transaction() as s:
            await s.execute(
                text("DELETE FROM prestation_catalogue WHERE entreprise_id IN (:a, :b)"),
                {"a": d.entreprise_a, "b": d.entreprise_b},
            )  # ON DELETE CASCADE vers alias_prestation


async def _ids_alias_reels(d: DeuxEntreprises) -> set[UUID]:
    async with backoffice_transaction() as s:
        rows = await s.execute(
            text("SELECT id FROM alias_prestation WHERE entreprise_id IN (:a, :b)"),
            {"a": d.entreprise_a, "b": d.entreprise_b},
        )
        return set(rows.scalars().all())


async def test_contexte_a_ne_peut_pas_supprimer_b(
    deux_entreprises: DeuxEntreprises, catalogues: Catalogues
) -> None:
    d, c = deux_entreprises, catalogues
    async with tenant_transaction(d.entreprise_a) as s:
        cible_b = _dml(
            await s.execute(text("DELETE FROM alias_prestation WHERE id = :b"), {"b": c.alias_b})
        )
        prestation_b = _dml(
            await s.execute(
                text("DELETE FROM alias_prestation WHERE prestation_id = :p"),
                {"p": c.prestation_b},
            )
        )
    assert cible_b.rowcount == 0
    assert prestation_b.rowcount == 0
    assert await _ids_alias_reels(d) == {c.alias_a, c.alias_b}


async def test_delete_sans_where_ne_touche_que_le_tenant(
    deux_entreprises: DeuxEntreprises, catalogues: Catalogues
) -> None:
    d, c = deux_entreprises, catalogues
    async with tenant_transaction(d.entreprise_a) as s:
        supprimes = _dml(await s.execute(text("DELETE FROM alias_prestation RETURNING id")))
        ids = set(supprimes.scalars().all())
    assert ids == {c.alias_a}
    assert await _ids_alias_reels(d) == {c.alias_b}


async def test_delete_interdit_sur_les_referentiels(deux_entreprises: DeuxEntreprises) -> None:
    """MPD §6.1 : aucune suppression physique de client, même dans son propre tenant."""
    d = deux_entreprises
    with pytest.raises(DBAPIError) as exc_info:
        async with tenant_transaction(d.entreprise_a) as s:
            await s.execute(text("DELETE FROM client WHERE id = :a"), {"a": d.client_a})
    assert _sqlstate(exc_info.value) == INSUFFICIENT_PRIVILEGE


# ---------------------------------------------------------------------------
# d) Non-fuite du contexte via une connexion réellement réutilisée du pool
# ---------------------------------------------------------------------------


@pytest.fixture
async def pool_app_une_connexion() -> AsyncIterator[None]:
    """Remplace le sessionmaker app_user par un pool d'UNE connexion : la transaction
    suivante réutilise forcément la même connexion physique que tenant_transaction()."""
    engine = create_async_engine(
        get_settings().database_url("DATABASE_URL_APP"), pool_size=1, max_overflow=0
    )
    precedent = database._sessionmakers.get(DbRole.APP)
    database._sessionmakers[DbRole.APP] = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield
    finally:
        if precedent is None:
            database._sessionmakers.pop(DbRole.APP, None)
        else:
            database._sessionmakers[DbRole.APP] = precedent
        await engine.dispose()


_ETAT_CONNEXION = text(
    "SELECT pg_backend_pid(), app_entreprise_id(), app_utilisateur_id(), "
    "(SELECT count(*) FROM client)"
)


async def _etat_connexion_suivante() -> tuple[int, UUID | None, UUID | None, int]:
    async with get_sessionmaker(DbRole.APP)() as s, s.begin():
        pid, ent, util, nb = (await s.execute(_ETAT_CONNEXION)).one()
    return pid, ent, util, nb


@pytest.mark.usefixtures("pool_app_une_connexion")
async def test_pool_sans_contexte_apres_commit(deux_entreprises: DeuxEntreprises) -> None:
    d = deux_entreprises
    async with tenant_transaction(d.entreprise_a, uuid4()) as s:
        pid_tenant, ent, util, nb = (await s.execute(_ETAT_CONNEXION)).one()
    assert (ent, nb) == (d.entreprise_a, 1) and util is not None

    pid, ent, util, nb = await _etat_connexion_suivante()
    assert pid == pid_tenant, "le test doit réutiliser la même connexion physique"
    assert (ent, util, nb) == (None, None, 0)


@pytest.mark.usefixtures("pool_app_une_connexion")
async def test_pool_sans_contexte_apres_rollback(deux_entreprises: DeuxEntreprises) -> None:
    d = deux_entreprises
    pid_tenant = 0
    with pytest.raises(RuntimeError, match="échec métier simulé"):
        async with tenant_transaction(d.entreprise_a, uuid4()) as s:
            pid_tenant = (await s.execute(text("SELECT pg_backend_pid()"))).scalar_one()
            raise RuntimeError("échec métier simulé")

    pid, ent, util, nb = await _etat_connexion_suivante()
    assert pid == pid_tenant
    assert (ent, util, nb) == (None, None, 0)


@pytest.mark.usefixtures("pool_app_une_connexion")
async def test_pool_contexte_b_ne_voit_pas_les_donnees_de_a(
    deux_entreprises: DeuxEntreprises,
) -> None:
    """A puis B sur la même connexion : B ne voit que B (aucun résidu du contexte A)."""
    d = deux_entreprises
    async with tenant_transaction(d.entreprise_a) as s:
        pid_a = (await s.execute(text("SELECT pg_backend_pid()"))).scalar_one()
    async with tenant_transaction(d.entreprise_b) as s:
        pid_b, ent, _, _ = (await s.execute(_ETAT_CONNEXION)).one()
        clients = (await s.execute(text("SELECT id FROM client"))).scalars().all()
    assert pid_a == pid_b
    assert ent == d.entreprise_b
    assert clients == [d.client_b]
