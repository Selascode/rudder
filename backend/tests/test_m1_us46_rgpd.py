"""US-46 (RGPD) : export ZIP, clôture/anonymisation artisan (E29) et back-office (B01),
purge S3 des logos (anciens compris) et audios, conservation des devis validés (art. L.123-22)."""

import io
import json
import uuid
import zipfile
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.core.config import get_settings
from app.core.database import DbRole, backoffice_transaction, get_sessionmaker, tenant_transaction
from app.core.storage import deposer_objet, lister_objets
from app.modules.m7_backoffice import app as bo_module
from app.modules.m7_backoffice import membres, totp
from tests.conftest import OutboxEmailSender, RegistreComptes, ip_aleatoire, owner_transaction
from tests.test_m1_auth import Compte
from tests.test_m2_ia import WEBM, _compte_ia, _ecrit, _vocal


def _h(compte: Compte) -> dict[str, str]:
    return {"Authorization": f"Bearer {compte.access_token}"}


@pytest.fixture
async def compte_a(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_ia(client, outbox, registre)


@pytest.fixture
async def compte_b(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_ia(client, outbox, registre)


async def test_export_rgpd_zip_complet_et_isole(
    client: AsyncClient, compte_a: Compte, compte_b: Compte
) -> None:
    # Données chez A (dont formule Excel dangereuse) et sentinelle chez B.
    p_a = await client.post(
        "/prestations",
        headers=_h(compte_a),
        json={
            "designation": "=SUM(A1:A9) Carrelage",
            "type_ligne": "MAIN_OEUVRE",
            "unite": "M2",
            "prix_unitaire_ht": "48.50",
        },
    )
    assert p_a.status_code == 201
    c_a = await client.post(
        "/clients",
        headers=_h(compte_a),
        json={
            "type_client": "PARTICULIER",
            "nom_ou_raison_sociale": "Mme Export Alpha",
            "adresse_facturation": "12 rue des Fleurs, 35000 Rennes",
            "chantier": {"libelle": "Cuisine", "adresse_chantier": "12 rue des Fleurs"},
        },
    )
    assert c_a.status_code == 201
    d_a = await client.post(
        "/devis",
        headers=_h(compte_a),
        json={
            "client_id": c_a.json()["id"],
            "objet": "Cuisine Alpha",
            "lignes": [{"prestation_id": p_a.json()["id"], "quantite": "10"}],
        },
    )
    assert d_a.status_code == 201

    # Sentinelle chez B : ne doit jamais apparaître dans l'export de A.
    p_b = await client.post(
        "/prestations",
        headers=_h(compte_b),
        json={
            "designation": "SECRET-ENTREPRISE-B-999",
            "type_ligne": "FORFAIT",
            "unite": "FORFAIT",
            "prix_unitaire_ht": "999.00",
        },
    )
    assert p_b.status_code == 201

    r = await client.get("/me/export", headers=_h(compte_a))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/zip")
    assert "export-rudder-" in r.headers["content-disposition"]

    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        noms = set(zf.namelist())
        assert noms == {
            "donnees.json",
            "catalogue.csv",
            "clients.csv",
            "devis.csv",
            "factures.csv",
            "LISEZMOI.txt",
        }
        brut_json = zf.read("donnees.json").decode("utf-8")
        assert "SECRET-ENTREPRISE-B-999" not in brut_json
        assert "password_hash" not in brut_json
        donnees = json.loads(brut_json)
        assert donnees["utilisateur"]["email"] == compte_a.email
        assert len(donnees["catalogue"]) == 1
        assert donnees["catalogue"][0]["prix_unitaire_ht"] == "48.50"
        assert len(donnees["clients"]) == 1
        assert len(donnees["clients"][0]["chantiers"]) == 1
        assert len(donnees["devis"]) == 1
        assert donnees["devis"][0]["total_ht"] == "485.00"

        # Neutralisation de formule Excel dans catalogue.csv.
        csv_cat = zf.read("catalogue.csv").decode("utf-8-sig")
        assert "'=SUM(A1:A9) Carrelage" in csv_cat
        assert "SECRET-ENTREPRISE-B-999" not in csv_cat


async def test_cloture_artisan_anonymise_purge_s3_et_conserve_devis_valide(
    client: AsyncClient, compte_a: Compte, compte_b: Compte
) -> None:
    eid = compte_a.entreprise_id
    # Profil complet pour pouvoir valider un devis + déposer 2 logos (l'ancien doit aussi partir).
    await client.patch(
        "/entreprise",
        headers=_h(compte_a),
        json={
            "nom_commercial": "Atelier Clôture",
            "forme_juridique": "EI",
            "siret": "44306184100047",
            "immatriculation_registre": "RM Rennes 443 061 841",
            "adresse_siege": "1 rue Neuve, 35000 Rennes",
            "email_contact": compte_a.email,
            "telephone_contact": "0600000001",
            "iban_rib": "FR7630006000011234567890189",
            "regime_tva": "FRANCHISE_BASE",
            "soumis_decennale": False,
            "conditions_paiement_defaut": "Paiement à 30 jours",
            "mediateur_consommation": "Médiateur Test",
        },
    )
    cli = (
        await client.post(
            "/clients",
            headers=_h(compte_a),
            json={
                "type_client": "PARTICULIER",
                "nom_ou_raison_sociale": "M. Client Conservé",
                "adresse_facturation": "3 rue de la Paix, 35000 Rennes",
            },
        )
    ).json()
    devis_valide = (
        await client.post(
            "/devis",
            headers=_h(compte_a),
            json={
                "client_id": cli["id"],
                "objet": "Travaux validés",
                "lignes": [
                    {
                        "designation": "Peinture",
                        "type_ligne": "MAIN_OEUVRE",
                        "unite": "M2",
                        "quantite": "10",
                        "prix_unitaire_ht": "30.00",
                        "taux_tva": "0.00",
                    }
                ],
            },
        )
    ).json()
    val = await client.post(f"/devis/{devis_valide['id']}/valider", headers=_h(compte_a))
    assert val.status_code == 200
    # Brouillon non validé (doit être supprimé) + saisie écrite + vocal (doivent être purgés).
    brouillon = (
        await client.post(
            "/devis",
            headers=_h(compte_a),
            json={"objet": "Brouillon jetable"},
        )
    ).json()
    await _ecrit(client, compte_a, texte="Saisie à effacer à la clôture")
    await _vocal(client, compte_a, contenu=WEBM)

    # Deux objets logos S3 (ancien + courant) et vérification que le PDF validé existe.
    reglages = get_settings()
    await deposer_objet(f"{reglages.S3_PREFIX_MEDIAS}{eid}/logo/ancien.png", b"old", "image/png")
    await deposer_objet(f"{reglages.S3_PREFIX_MEDIAS}{eid}/logo/actuel.png", b"new", "image/png")
    assert len(await lister_objets(f"{reglages.S3_PREFIX_MEDIAS}{eid}/")) == 2
    assert len(await lister_objets(f"{reglages.S3_PREFIX_AUDIOS}{eid}/")) >= 1
    assert len(await lister_objets(f"{reglages.S3_PREFIX_PDFS}{eid}/")) == 1

    # Mauvaise confirmation -> 422 ; mauvais mot de passe -> 401.
    assert (
        await client.post(
            "/me/cloturer",
            headers=_h(compte_a),
            json={"mot_de_passe": compte_a.mot_de_passe, "confirmation": "OUI"},
        )
    ).status_code == 422
    assert (
        await client.post(
            "/me/cloturer",
            headers=_h(compte_a),
            json={"mot_de_passe": "MauvaisMotDePasse!99", "confirmation": "SUPPRIMER"},
        )
    ).status_code == 401

    # Clôture valide.
    ok = await client.post(
        "/me/cloturer",
        headers=_h(compte_a),
        json={"mot_de_passe": compte_a.mot_de_passe, "confirmation": "SUPPRIMER"},
    )
    assert ok.status_code == 200

    # Connexion impossible ensuite ; entreprise B toujours intacte.
    assert (
        await client.post(
            "/auth/login",
            json={"email": compte_a.email, "password": compte_a.mot_de_passe},
        )
    ).status_code == 401
    assert (await client.get("/me", headers=_h(compte_b))).status_code == 200

    # Vérifications SQL : entreprise CLOTURE, utilisateur anonymisé, saisie purgée, brouillon
    # supprimé, devis validé conservé, journal_administration tracé sous UTILISATEUR.
    async with owner_transaction() as s:
        ent = (
            (
                await s.execute(
                    text(
                        "SELECT statut_abonnement, cloture_le, iban_rib, logo_url "
                        "FROM entreprise WHERE id = :e"
                    ),
                    {"e": eid},
                )
            )
            .mappings()
            .one()
        )
        assert ent["statut_abonnement"] == "CLOTURE"
        assert ent["cloture_le"] is not None
        assert ent["iban_rib"] is None and ent["logo_url"] is None

        u = (
            (
                await s.execute(
                    text(
                        "SELECT email, password_hash, supprime_le "
                        "FROM utilisateur WHERE entreprise_id = :e"
                    ),
                    {"e": eid},
                )
            )
            .mappings()
            .one()
        )
        assert u["email"].endswith("@anonymized.local")
        assert u["password_hash"] == "ANONYMIZED"
        assert u["supprime_le"] is not None

        nb_saisies_non_vides = await s.scalar(
            text(
                "SELECT count(*) FROM saisie_ecrite "
                "WHERE entreprise_id = :e AND texte_saisi IS NOT NULL"
            ),
            {"e": eid},
        )
        assert nb_saisies_non_vides == 0

        nb_br = await s.scalar(
            text("SELECT count(*) FROM devis WHERE id = :id"), {"id": brouillon["id"]}
        )
        assert nb_br == 0
        nb_val = await s.scalar(
            text("SELECT count(*) FROM devis WHERE id = :id"), {"id": devis_valide["id"]}
        )
        assert nb_val == 1

        journal = (
            (
                await s.execute(
                    text(
                        "SELECT acteur_type, action FROM journal_administration "
                        "WHERE entreprise_id = :e AND action = 'CLOTURE_ANONYMISATION_RGPD'"
                    ),
                    {"e": eid},
                )
            )
            .mappings()
            .all()
        )
        assert len(journal) == 1 and journal[0]["acteur_type"] == "UTILISATEUR"

    # Vérifications S3 : logos (ancien + courant) et audios purgés ; PDF validé conservé !
    assert await lister_objets(f"{reglages.S3_PREFIX_MEDIAS}{eid}/") == []
    assert await lister_objets(f"{reglages.S3_PREFIX_AUDIOS}{eid}/") == []
    assert len(await lister_objets(f"{reglages.S3_PREFIX_PDFS}{eid}/")) == 1


async def test_cloture_backoffice_journalisee_et_isolation_roles(
    client: AsyncClient,
    compte_a: Compte,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BACKOFFICE_JWT_SECRET", "secret-backoffice-tests-us46-32-caracteres")
    get_settings.cache_clear()
    email_bo = f"equipe-us46-{uuid.uuid4().hex[:8]}@rudder-tests.example.com"
    secret_bo = await membres.creer(email_bo, "Équipe RGPD", "MotDePasse!Equipe2026")
    try:
        # Isolation SQL des rôles : app_user ne peut pas appeler cloturer_compte_equipe,
        # backoffice_user ne peut pas appeler cloturer_mon_compte.
        with pytest.raises(ProgrammingError):
            async with tenant_transaction(compte_a.entreprise_id, compte_a.utilisateur_id) as s:
                await s.execute(
                    text("SELECT cloturer_compte_equipe(:e, :a, 'test')"),
                    {"e": compte_a.entreprise_id, "a": uuid.uuid4()},
                )
        with pytest.raises(ProgrammingError):
            async with backoffice_transaction() as s:
                await s.execute(text("SELECT cloturer_mon_compte()"))

        # Objet logo S3 pour vérifier la purge côté back-office.
        reglages = get_settings()
        eid = compte_a.entreprise_id
        await deposer_objet(f"{reglages.S3_PREFIX_MEDIAS}{eid}/logo/bo.png", b"logo", "image/png")

        async with AsyncClient(
            transport=ASGITransport(app=bo_module.app, client=(ip_aleatoire(), 4242)),
            base_url="http://backoffice",
        ) as bo:
            login = await bo.post(
                "/admin/connexion",
                json={
                    "email": email_bo,
                    "mot_de_passe": "MotDePasse!Equipe2026",
                    "code_totp": totp.code(secret_bo, totp.pas(datetime.now(UTC))),
                },
            )
            assert login.status_code == 200
            bo_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

            # Motif trop court refusé (422).
            assert (
                await bo.post(
                    f"/admin/pilotes/{eid}/cloturer",
                    headers=bo_headers,
                    json={"motif": "ab"},
                )
            ).status_code == 422

            # Clôture valide.
            r = await bo.post(
                f"/admin/pilotes/{eid}/cloturer",
                headers=bo_headers,
                json={"motif": "Demande écrite de clôture du pilote"},
            )
            assert r.status_code == 200
            assert r.json()["statut_abonnement"] == "CLOTURE"
            assert r.json()["cloture_le"] is not None

            # Double clôture -> 409.
            assert (
                await bo.post(
                    f"/admin/pilotes/{eid}/cloturer",
                    headers=bo_headers,
                    json={"motif": "Deuxième essai"},
                )
            ).status_code == 409

            # Journal contient l'entrée EQUIPE avec le motif.
            j = await bo.get(
                "/admin/journal",
                headers=bo_headers,
                params={"entreprise_id": str(eid)},
            )
            assert j.status_code == 200
            entrees = [e for e in j.json() if e["action"] == "CLOTURE_ANONYMISATION_RGPD"]
            assert len(entrees) == 1
            assert entrees[0]["acteur_type"] == "EQUIPE"
            assert entrees[0]["details"]["motif"] == "Demande écrite de clôture du pilote"

        assert await lister_objets(f"{reglages.S3_PREFIX_MEDIAS}{eid}/") == []
    finally:
        async with owner_transaction() as s:
            await s.execute(
                text("DELETE FROM membre_equipe WHERE lower(email) LIKE 'equipe-us46-%'")
            )
        get_settings.cache_clear()
        _ = get_sessionmaker(DbRole.APP)
