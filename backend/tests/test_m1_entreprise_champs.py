"""Code APE et date de validité de la décennale (migration 0004, DEC-018).

Base : migration aller-retour, contrainte du code APE, indépendance de `profil_complet`,
isolation RLS entre deux entreprises, `snapshot_legal` figé par `valider_devis`.
API : `PATCH /entreprise` et `GET /me` (validation, normalisation, `decennale_expiree`).
"""

import json
import random
from datetime import date, timedelta
from typing import Any
from uuid import UUID

import asyncpg
import pytest
from httpx import AsyncClient
from sqlalchemy import CursorResult, Result, text
from sqlalchemy.exc import DBAPIError

from app.core.database import DbRole, get_sessionmaker, tenant_transaction
from app.modules.m1_auth.repository import sqlstate
from app.modules.m1_auth.schemas import aujourd_hui_legal
from tests.conftest import DeuxEntreprises, OutboxEmailSender, RegistreComptes
from tests.outils_migrations import alembic, dsn_asyncpg
from tests.test_m1_auth import _compte_verifie, _profil_complet

# ---------------------------------------------------------------------------
# Migration 0004 : aller-retour sur base jetable
# ---------------------------------------------------------------------------

_ETAT_SQL = """
SELECT
  pg_get_functiondef('valider_devis(uuid)'::regprocedure) AS fonction,
  (SELECT proacl::text FROM pg_proc
    WHERE oid = 'valider_devis(uuid)'::regprocedure) AS droits_fonction,
  (SELECT pg_get_expr(d.adbin, d.adrelid) FROM pg_attrdef d
     JOIN pg_attribute a ON a.attrelid = d.adrelid AND a.attnum = d.adnum
    WHERE d.adrelid = 'entreprise'::regclass AND a.attname = 'profil_complet') AS profil_complet,
  ARRAY(SELECT column_name || ':' || data_type FROM information_schema.columns
         WHERE table_name = 'entreprise' AND column_name IN ('code_ape', 'decennale_date_validite')
         ORDER BY column_name) AS colonnes,
  ARRAY(SELECT column_name::text FROM information_schema.column_privileges
         WHERE table_name = 'entreprise' AND grantee = 'app_user' AND privilege_type = 'UPDATE'
           AND column_name IN ('code_ape', 'decennale_date_validite')
         ORDER BY column_name) AS droits_update,
  EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_entreprise_code_ape') AS contrainte_ape,
  (SELECT relforcerowsecurity FROM pg_class WHERE oid = 'entreprise'::regclass) AS force_rls
"""


async def _etat(url_owner: str) -> asyncpg.Record:
    conn = await asyncpg.connect(dsn_asyncpg(url_owner))
    try:
        etat = await conn.fetchrow(_ETAT_SQL)
    finally:
        await conn.close()
    assert etat is not None
    return etat


async def test_migration_0004_aller_retour(base_jetable: str) -> None:
    await alembic(base_jetable, "upgrade", "0003")
    avant = await _etat(base_jetable)
    assert avant["colonnes"] == [] and not avant["contrainte_ape"]

    await alembic(base_jetable, "upgrade", "0004")
    apres = await _etat(base_jetable)
    assert apres["colonnes"] == ["code_ape:character varying", "decennale_date_validite:date"]
    assert apres["droits_update"] == ["code_ape", "decennale_date_validite"]
    assert apres["contrainte_ape"] and apres["force_rls"]
    assert "'code_ape', e.code_ape" in apres["fonction"]
    assert "'decennale_date_validite', e.decennale_date_validite" in apres["fonction"]
    # CREATE OR REPLACE conserve les droits ; profil_complet n'est pas redéfini.
    assert apres["droits_fonction"] == avant["droits_fonction"]
    assert apres["profil_complet"] == avant["profil_complet"]

    await alembic(base_jetable, "downgrade", "0003")
    retour = await _etat(base_jetable)
    assert retour["colonnes"] == [] and not retour["contrainte_ape"]
    assert retour["fonction"] == avant["fonction"], "valider_devis doit revenir à la version du MPD"
    assert retour["droits_fonction"] == avant["droits_fonction"]


# ---------------------------------------------------------------------------
# Base de développement (migrée en head)
# ---------------------------------------------------------------------------


def _profil_complet_franchise(nom: str) -> dict[str, Any]:
    """Profil légal minimal d'une entreprise en franchise en base (profil_complet = true)."""
    return {
        "nom_commercial": f"Test 0004 {nom}",
        "forme_juridique": "EI",
        # Unicité du SIRET (index partiel) : valeur aléatoire, la base ne contrôle que le format.
        "siret": "".join(random.choices("0123456789", k=14)),
        "immatriculation_registre": "RM 75",
        "adresse_siege": "1 rue de la Paix, 75002 Paris",
        "email_contact": "contact@rudder-tests.example.com",
        "telephone_contact": "0102030405",
        "iban_rib": "FR7630006000011234567890189",
        "conditions_paiement_defaut": "Paiement à réception",
        "regime_tva": "FRANCHISE_BASE",
        "soumis_decennale": True,
        "decennale_assureur": "Assureur Test",
        "decennale_assureur_adresse": "10 avenue de l'Assurance, 79000 Niort",
        "decennale_numero": "DEC-123",
        "decennale_zone": "France métropolitaine",
        "mediateur_consommation": "Médiateur Test, 1 rue du Médiateur, 75001 Paris",
    }


def _lignes_modifiees(resultat: Result[Any]) -> int:
    """UPDATE : CursorResult à l'exécution (seul porteur de rowcount), vérifié et non casté."""
    assert isinstance(resultat, CursorResult)
    return resultat.rowcount


async def _modifier(entreprise_id: UUID, champs: dict[str, Any]) -> None:
    """UPDATE de l'entreprise en tant qu'app_user dans son propre contexte (droits par colonne)."""
    affectations = ", ".join(f"{c} = :{c}" for c in champs)
    async with tenant_transaction(entreprise_id) as s:
        resultat = await s.execute(
            text(f"UPDATE entreprise SET {affectations} WHERE id = :_id"),
            {**champs, "_id": entreprise_id},
        )
        assert _lignes_modifiees(resultat) == 1


async def _lire(entreprise_id: UUID, *colonnes: str) -> dict[str, Any]:
    async with tenant_transaction(entreprise_id) as s:
        ligne = (
            await s.execute(
                text(f"SELECT {', '.join(colonnes)} FROM entreprise WHERE id = :id"),
                {"id": entreprise_id},
            )
        ).one()
    return dict(ligne._mapping)


# 23514 : check_violation (ck_entreprise_code_ape) ; 22001 : plus de 5 caractères (varchar(5)).
@pytest.mark.parametrize(
    ("valeur", "code_attendu"),
    [
        ("4322a", "23514"),
        ("4322", "23514"),
        ("ABCDE", "23514"),
        ("", "23514"),
        ("43.22A", "22001"),
        ("4322AB", "22001"),
    ],
)
async def test_code_ape_invalide_refuse_par_la_base(
    deux_entreprises: DeuxEntreprises, valeur: str, code_attendu: str
) -> None:
    with pytest.raises(DBAPIError) as exc:
        await _modifier(deux_entreprises.entreprise_a, {"code_ape": valeur})
    assert sqlstate(exc.value) == code_attendu


async def test_code_ape_et_date_acceptes_puis_effaces(deux_entreprises: DeuxEntreprises) -> None:
    a = deux_entreprises.entreprise_a
    await _modifier(a, {"code_ape": "4322A", "decennale_date_validite": date(2027, 12, 31)})
    assert await _lire(a, "code_ape", "decennale_date_validite") == {
        "code_ape": "4322A",
        "decennale_date_validite": date(2027, 12, 31),
    }
    await _modifier(a, {"code_ape": None, "decennale_date_validite": None})
    assert await _lire(a, "code_ape", "decennale_date_validite") == {
        "code_ape": None,
        "decennale_date_validite": None,
    }


async def test_profil_complet_ne_depend_pas_des_nouveaux_champs(
    deux_entreprises: DeuxEntreprises,
) -> None:
    a = deux_entreprises.entreprise_a
    # Profil incomplet : les renseigner ne le complète pas.
    await _modifier(a, {"code_ape": "4322A", "decennale_date_validite": date(2027, 12, 31)})
    assert (await _lire(a, "profil_complet"))["profil_complet"] is False

    # Profil complet : les effacer ne le rend pas incomplet.
    await _modifier(a, _profil_complet_franchise("A"))
    assert (await _lire(a, "profil_complet"))["profil_complet"] is True
    await _modifier(a, {"code_ape": None, "decennale_date_validite": None})
    assert (await _lire(a, "profil_complet"))["profil_complet"] is True


async def test_isolation_rls_des_nouveaux_champs(deux_entreprises: DeuxEntreprises) -> None:
    a, b = deux_entreprises.entreprise_a, deux_entreprises.entreprise_b
    await _modifier(a, {"code_ape": "4322A", "decennale_date_validite": date(2027, 12, 31)})

    async with tenant_transaction(b) as s:
        lus = (
            await s.execute(
                text("SELECT code_ape, decennale_date_validite FROM entreprise WHERE id = :id"),
                {"id": a},
            )
        ).all()
        assert lus == [], "B ne doit pas lire les champs de A"
        modifie = await s.execute(
            text(
                "UPDATE entreprise SET code_ape = '1111Z', decennale_date_validite = NULL "
                "WHERE id = :id"
            ),
            {"id": a},
        )
        assert _lignes_modifiees(modifie) == 0

    assert await _lire(a, "code_ape", "decennale_date_validite") == {
        "code_ape": "4322A",
        "decennale_date_validite": date(2027, 12, 31),
    }


async def test_snapshot_legal_fige_les_champs(deux_entreprises: DeuxEntreprises) -> None:
    """valider_devis fige code APE, validité et adresse de l'assureur dans snapshot_legal.

    Un devis validé est immuable et le journal d'audit en ajout seul : tout le scénario
    app_user s'exécute dans une transaction ANNULÉE (aucune trace, aucun numéro consommé).
    """
    a, client = deux_entreprises.entreprise_a, deux_entreprises.client_a
    profil = _profil_complet_franchise("A")
    await _modifier(
        a, {**profil, "code_ape": "4322A", "decennale_date_validite": date(2027, 12, 31)}
    )

    async with get_sessionmaker(DbRole.APP)() as s:
        await s.begin()
        try:
            await s.execute(
                text(
                    "SELECT set_config('app.entreprise_id', :e, true), "
                    "set_config('app.utilisateur_id', '', true)"
                ),
                {"e": str(a)},
            )
            await s.execute(
                text("UPDATE client SET adresse_facturation = :adr WHERE id = :id"),
                {"adr": "5 rue du Client, 69001 Lyon", "id": client},
            )
            dossier = (
                await s.execute(
                    text("INSERT INTO dossier_devis (entreprise_id) VALUES (:e) RETURNING id"),
                    {"e": a},
                )
            ).scalar_one()
            devis = (
                await s.execute(
                    text(
                        "INSERT INTO devis (entreprise_id, dossier_id, client_id, mode_creation, "
                        "total_ht, total_tva, total_ttc) "
                        "VALUES (:e, :d, :c, 'MANUEL', 100, 0, 100) RETURNING id"
                    ),
                    {"e": a, "d": dossier, "c": client},
                )
            ).scalar_one()
            await s.execute(
                text(
                    "INSERT INTO ligne_devis (entreprise_id, devis_id, ordre, designation, "
                    "type_ligne, unite, quantite, prix_unitaire_ht, taux_tva, total_ligne_ht) "
                    "VALUES (:e, :d, 1, 'Forfait test', 'FORFAIT', 'FORFAIT', 1, 100, 0, 100)"
                ),
                {"e": a, "d": devis},
            )
            await s.execute(
                text("UPDATE devis SET statut = 'A_VALIDER' WHERE id = :d"), {"d": devis}
            )
            brut = (
                await s.execute(
                    text("SELECT (valider_devis(:d)).snapshot_legal::text"), {"d": devis}
                )
            ).scalar_one()
        finally:
            await s.rollback()

    entreprise = json.loads(brut)["entreprise"]
    assert entreprise["code_ape"] == "4322A"
    assert entreprise["decennale_date_validite"] == "2027-12-31"
    assert entreprise["decennale_assureur_adresse"] == profil["decennale_assureur_adresse"]


# ---------------------------------------------------------------------------
# API : PATCH /entreprise et GET /me
# ---------------------------------------------------------------------------


async def test_api_expose_et_modifie_les_champs(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    me = (await client.get("/me", headers=compte.auth)).json()["entreprise"]
    assert me["code_ape"] is None
    assert me["decennale_date_validite"] is None
    assert me["decennale_expiree"] is False

    resp = await client.patch(
        "/entreprise",
        json={"code_ape": "43.22a", "decennale_date_validite": "2027-12-31"},
        headers=compte.auth,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["code_ape"] == "4322A"  # saisie Insee normalisée (DEC-018)
    assert resp.json()["decennale_date_validite"] == "2027-12-31"

    me = (await client.get("/me", headers=compte.auth)).json()["entreprise"]
    assert (me["code_ape"], me["decennale_date_validite"]) == ("4322A", "2027-12-31")

    resp = await client.patch(
        "/entreprise", json={"code_ape": None, "decennale_date_validite": None}, headers=compte.auth
    )
    assert resp.status_code == 200
    assert (resp.json()["code_ape"], resp.json()["decennale_date_validite"]) == (None, None)


@pytest.mark.parametrize(
    "corps",
    [
        {"code_ape": "4322"},
        {"code_ape": "ABCDE"},
        {"code_ape": "4322AB"},
        {"code_ape": ""},
        {"code_ape": 4322},
        {"decennale_date_validite": "31/12/2027"},
        {"decennale_date_validite": "2027-13-01"},
        {"decennale_date_validite": "2027-02-30"},
        {"decennale_date_validite": "demain"},
        {"decennale_date_validite": 1830211200},
    ],
)
async def test_api_refuse_les_valeurs_invalides(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    corps: dict[str, object],
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    resp = await client.patch("/entreprise", json=corps, headers=compte.auth)
    assert resp.status_code == 422, resp.text
    me = (await client.get("/me", headers=compte.auth)).json()["entreprise"]
    assert (me["code_ape"], me["decennale_date_validite"]) == (None, None)


async def test_api_profil_complet_inchange(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    resp = await client.patch(
        "/entreprise",
        json={"code_ape": "4322A", "decennale_date_validite": "2027-12-31"},
        headers=compte.auth,
    )
    assert resp.json()["profil_complet"] is False

    resp = await client.patch("/entreprise", json=_profil_complet(), headers=compte.auth)
    assert resp.json()["profil_complet"] is True
    resp = await client.patch(
        "/entreprise", json={"code_ape": None, "decennale_date_validite": None}, headers=compte.auth
    )
    assert resp.json()["profil_complet"] is True


@pytest.mark.parametrize(
    ("decalage_jours", "soumis", "expiree"),
    [
        (-1, True, True),  # hier : expirée
        (0, True, False),  # aujourd'hui : encore valable (« valable jusqu'au »)
        (1, True, False),  # demain
        (-1, False, False),  # non soumis à la décennale : jamais d'alerte
    ],
)
async def test_api_decennale_expiree(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    decalage_jours: int,
    soumis: bool,
    expiree: bool,
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    echeance = aujourd_hui_legal() + timedelta(days=decalage_jours)
    resp = await client.patch(
        "/entreprise",
        json={"soumis_decennale": soumis, "decennale_date_validite": echeance.isoformat()},
        headers=compte.auth,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["decennale_expiree"] is expiree
    me = (await client.get("/me", headers=compte.auth)).json()["entreprise"]
    assert me["decennale_expiree"] is expiree


async def test_api_decennale_expiree_ne_bloque_pas_le_profil(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """Avertissement seulement : une attestation expirée n'empêche ni l'enregistrement ni
    un profil complet (donc la validation d'un devis reste possible, DEC-018)."""
    compte = await _compte_verifie(client, outbox, registre)
    resp = await client.patch(
        "/entreprise",
        json={**_profil_complet(), "decennale_date_validite": "2020-01-31"},
        headers=compte.auth,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["decennale_expiree"] is True
    assert resp.json()["profil_complet"] is True


async def test_api_isolation_entre_deux_entreprises(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)
    await client.patch(
        "/entreprise",
        json={"code_ape": "4322A", "decennale_date_validite": "2027-12-31"},
        headers=a.auth,
    )
    await client.patch("/entreprise", json={"code_ape": "4321A"}, headers=b.auth)

    me_a = (await client.get("/me", headers=a.auth)).json()["entreprise"]
    me_b = (await client.get("/me", headers=b.auth)).json()["entreprise"]
    assert (me_a["code_ape"], me_a["decennale_date_validite"]) == ("4322A", "2027-12-31")
    assert (me_b["code_ape"], me_b["decennale_date_validite"]) == ("4321A", None)


@pytest.mark.parametrize(
    "corps",
    [
        {"capital_social": 10000},
        {"capital_social": 10000.5},
        {"taux_tva_defaut": 20},
        {"taux_tva_defaut": 5.5},
        {"acompte_pourcentage_defaut": 30},
        {"capital_social": "-100.00"},
        {"taux_tva_defaut": "120.00"},
    ],
)
async def test_api_refuse_decimaux_numeriques_rg03(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    corps: dict[str, object],
) -> None:
    """RG_03 : champs décimaux de l'entreprise refusent les nombres JSON."""
    compte = await _compte_verifie(client, outbox, registre)
    resp = await client.patch("/entreprise", json=corps, headers=compte.auth)
    assert resp.status_code == 422, resp.text


async def test_api_accepte_decimaux_texte_rg03(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    resp = await client.patch(
        "/entreprise",
        json={
            "capital_social": "10000.00",
            "taux_tva_defaut": "10.00",
            "acompte_pourcentage_defaut": "30.00",
        },
        headers=compte.auth,
    )
    assert resp.status_code == 200, resp.text
    donnees = resp.json()
    assert donnees["capital_social"] == "10000.00"
    assert donnees["taux_tva_defaut"] == "10.00"
    assert donnees["acompte_pourcentage_defaut"] == "30.00"
