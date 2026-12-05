"""m4_clients : fiches clients et chantiers (version minimale), isolation RLS (RG_06).

API : création (avec chantier facultatif, tout ou rien), lecture, recherche, modification,
désactivation, validation. Base : isolation A/B, rattachement inter-entreprises refusé,
absence de DELETE, contrat de lecture pour m5.
"""

import dataclasses
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.database import tenant_transaction
from app.core.erreurs_sql import FOREIGN_KEY_VIOLATION, sqlstate
from app.modules.m4_clients import contrat, service
from app.modules.m4_clients.schemas import (
    ChantierCreate,
    ChantierUpdate,
    ClientCreate,
    ClientUpdate,
)
from tests.conftest import DeuxEntreprises, OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import Compte, _compte_verifie
from tests.test_m1_entreprise_champs import _lignes_modifiees

INSUFFICIENT_PRIVILEGE = "42501"
CHECK_VIOLATION = "23514"

CHANTIER = {"libelle": "Salle de bain", "adresse_chantier": "12 rue des Lilas, 69003 Lyon"}


async def _creer(client: AsyncClient, compte: Compte, **champs: object) -> dict[str, Any]:
    corps = {"nom_ou_raison_sociale": "DUPONT Jean", "type_client": "PARTICULIER"}
    resp = await client.post("/clients", json={**corps, **champs}, headers=compte.auth)
    assert resp.status_code == 201, resp.text
    donnees: dict[str, Any] = resp.json()
    return donnees


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


async def test_creer_un_client_avec_son_chantier(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    c = await _creer(
        client,
        compte,
        email="jean.dupont@example.com",
        telephone="06 12 34 56 78",
        adresse_facturation="12 rue des Lilas, 69003 Lyon",
        chantier={**CHANTIER, "notes_acces": "Digicode 1234"},
    )
    assert c["siret"] is None and c["actif"] is True
    assert len(c["chantiers"]) == 1
    chantier = c["chantiers"][0]
    assert (chantier["client_id"], chantier["libelle"], chantier["notes_acces"]) == (
        c["id"],
        "Salle de bain",
        "Digicode 1234",
    )

    lu = (await client.get(f"/clients/{c['id']}", headers=compte.auth)).json()
    assert lu == c


async def test_creer_un_client_pro_sans_chantier(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    c = await _creer(
        client,
        compte,
        nom_ou_raison_sociale="SARL Martin Rénovation",
        type_client="PRO",
        siret="123 456 789 00012",  # espaces de saisie retirés
    )
    assert (c["type_client"], c["siret"], c["chantiers"]) == ("PRO", "12345678900012", [])


async def test_modifier_un_client_et_effacer_un_champ(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    c = await _creer(client, compte, email="jean.dupont@example.com", chantier=CHANTIER)
    url = f"/clients/{c['id']}"

    resp = await client.patch(
        url,
        json={"telephone": "0478000000", "email": None, "adresse_facturation": "Lyon"},
        headers=compte.auth,
    )
    assert resp.status_code == 200, resp.text
    lu = resp.json()
    assert (lu["telephone"], lu["email"], lu["adresse_facturation"]) == ("0478000000", None, "Lyon")
    assert lu["chantiers"] == c["chantiers"]  # la fiche renvoie aussi les chantiers

    # PRO puis SIRET, puis retour en PARTICULIER avec effacement du SIRET.
    resp = await client.patch(
        url, json={"type_client": "PRO", "siret": "12345678900012"}, headers=compte.auth
    )
    assert (resp.json()["type_client"], resp.json()["siret"]) == ("PRO", "12345678900012")
    resp = await client.patch(
        url, json={"type_client": "PARTICULIER", "siret": None}, headers=compte.auth
    )
    assert (resp.json()["type_client"], resp.json()["siret"]) == ("PARTICULIER", None)

    assert (await client.patch(url, json={}, headers=compte.auth)).json()["id"] == c["id"]


async def test_siret_reserve_aux_pro_en_modification(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """ck_client_siret : la cohérence dépend de l'état en base, la violation donne 422."""
    compte = await _compte_verifie(client, outbox, registre)
    pro = await _creer(client, compte, type_client="PRO", siret="12345678900012")
    part = await _creer(client, compte)

    # PRO -> PARTICULIER en gardant le SIRET : refusé par la base.
    resp = await client.patch(
        f"/clients/{pro['id']}", json={"type_client": "PARTICULIER"}, headers=compte.auth
    )
    assert resp.status_code == 422
    assert resp.json()["detail"] == "Le SIRET n'est accepté que pour un client professionnel (PRO)"
    # SIRET seul sur un particulier : refusé par la base.
    resp = await client.patch(
        f"/clients/{part['id']}", json={"siret": "12345678900012"}, headers=compte.auth
    )
    assert resp.status_code == 422
    # SIRET + PARTICULIER dans la même requête : refusé par le schéma.
    resp = await client.patch(
        f"/clients/{pro['id']}",
        json={"type_client": "PARTICULIER", "siret": "12345678900012"},
        headers=compte.auth,
    )
    assert resp.status_code == 422
    assert (await client.get(f"/clients/{pro['id']}", headers=compte.auth)).json()["siret"] == (
        "12345678900012"
    )


async def test_liste_recherche_filtre_et_desactivation(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    dupont = await _creer(client, compte, nom_ou_raison_sociale="DUPONT Jean")
    await _creer(client, compte, nom_ou_raison_sociale="Martin_100%", type_client="PRO")
    await _creer(client, compte, nom_ou_raison_sociale="Bernard Léa")

    noms = [
        c["nom_ou_raison_sociale"]
        for c in (await client.get("/clients", headers=compte.auth)).json()
    ]
    assert noms == ["Bernard Léa", "DUPONT Jean", "Martin_100%"]
    assert "chantiers" not in (await client.get("/clients", headers=compte.auth)).json()[0]

    trouve = (await client.get("/clients?q=dup", headers=compte.auth)).json()
    assert [c["nom_ou_raison_sociale"] for c in trouve] == ["DUPONT Jean"]
    trouve = (await client.get("/clients", params={"q": "_1"}, headers=compte.auth)).json()
    assert [c["nom_ou_raison_sociale"] for c in trouve] == ["Martin_100%"]
    pros = (await client.get("/clients?type_client=PRO", headers=compte.auth)).json()
    assert [c["nom_ou_raison_sociale"] for c in pros] == ["Martin_100%"]
    resp = await client.get("/clients?type_client=AUTRE", headers=compte.auth)
    assert resp.status_code == 422

    resp = await client.patch(
        f"/clients/{dupont['id']}", json={"actif": False}, headers=compte.auth
    )
    assert resp.status_code == 200 and resp.json()["actif"] is False
    actifs = (await client.get("/clients", headers=compte.auth)).json()
    assert dupont["id"] not in [c["id"] for c in actifs]
    tous = (await client.get("/clients?inclure_inactifs=true", headers=compte.auth)).json()
    assert dupont["id"] in [c["id"] for c in tous]

    assert (await client.delete(f"/clients/{dupont['id']}", headers=compte.auth)).status_code == 405


async def test_chantiers_ajout_modification_desactivation(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    c = await _creer(client, compte, chantier=CHANTIER)
    premier = c["chantiers"][0]

    resp = await client.post(
        f"/clients/{c['id']}/chantiers",
        json={"libelle": "Cuisine", "adresse_chantier": "3 place Bellecour, 69002 Lyon"},
        headers=compte.auth,
    )
    assert resp.status_code == 201, resp.text
    cuisine = resp.json()
    assert (cuisine["client_id"], cuisine["notes_acces"]) == (c["id"], None)

    resp = await client.patch(
        f"/chantiers/{cuisine['id']}",
        json={"notes_acces": "Clé chez la gardienne"},
        headers=compte.auth,
    )
    assert resp.status_code == 200 and resp.json()["notes_acces"] == "Clé chez la gardienne"

    resp = await client.patch(
        f"/chantiers/{premier['id']}", json={"actif": False}, headers=compte.auth
    )
    assert resp.status_code == 200 and resp.json()["actif"] is False
    fiche = (await client.get(f"/clients/{c['id']}", headers=compte.auth)).json()
    assert [ch["libelle"] for ch in fiche["chantiers"]] == ["Cuisine"]  # actifs seulement

    for corps in ({"libelle": None}, {"adresse_chantier": "  "}, {"client_id": c["id"]}):
        resp = await client.patch(f"/chantiers/{cuisine['id']}", json=corps, headers=compte.auth)
        assert resp.status_code == 422, corps
    assert (
        await client.delete(f"/chantiers/{cuisine['id']}", headers=compte.auth)
    ).status_code == 405
    resp = await client.patch(f"/chantiers/{uuid4()}", json={"actif": False}, headers=compte.auth)
    assert resp.status_code == 404


@pytest.mark.parametrize(
    "surcharge",
    [
        {"nom_ou_raison_sociale": ""},
        {"nom_ou_raison_sociale": "   "},
        {"nom_ou_raison_sociale": "x" * 256},
        {"type_client": "ENTREPRISE"},
        {"type_client": "particulier"},
        {"siret": "12345678900012"},  # SIRET sur un PARTICULIER
        {"type_client": "PRO", "siret": "1234567890001"},  # 13 chiffres
        {"type_client": "PRO", "siret": "1234567890001A"},
        {"email": "pas-un-email"},
        {"email": ""},  # facultatif = null, pas chaîne vide
        {"telephone": "0" * 31},
        {"adresse_facturation": " "},
        {"actif": False},
        {"entreprise_id": str(uuid4())},
        {"chantier": {"libelle": "Cuisine"}},  # adresse manquante
        {"chantier": {"libelle": " ", "adresse_chantier": "Lyon"}},
        {"chantier": {**CHANTIER, "client_id": str(uuid4())}},
    ],
)
async def test_creation_refuse_les_valeurs_invalides(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    surcharge: dict[str, object],
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    corps = {"nom_ou_raison_sociale": "DUPONT Jean", "type_client": "PARTICULIER", **surcharge}
    resp = await client.post("/clients", json=corps, headers=compte.auth)
    assert resp.status_code == 422, resp.text
    assert (await client.get("/clients?inclure_inactifs=true", headers=compte.auth)).json() == []


@pytest.mark.parametrize("manquant", ["nom_ou_raison_sociale", "type_client"])
async def test_creation_exige_les_champs_obligatoires(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes, manquant: str
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    corps = {"nom_ou_raison_sociale": "DUPONT Jean", "type_client": "PARTICULIER"}
    del corps[manquant]
    assert (await client.post("/clients", json=corps, headers=compte.auth)).status_code == 422


@pytest.mark.parametrize(
    "corps",
    [
        {"nom_ou_raison_sociale": None},
        {"type_client": None},
        {"actif": None},
        {"email": "x@"},
        {"id": str(uuid4())},
    ],
)
async def test_modification_refuse_les_valeurs_invalides(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    corps: dict[str, object],
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    c = await _creer(client, compte)
    resp = await client.patch(f"/clients/{c['id']}", json=corps, headers=compte.auth)
    assert resp.status_code == 422, resp.text
    assert (await client.get(f"/clients/{c['id']}", headers=compte.auth)).json() == c


async def test_isolation_api_entre_deux_entreprises(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)
    c = await _creer(client, a, chantier=CHANTIER)
    url = f"/clients/{c['id']}"
    url_chantier = f"/chantiers/{c['chantiers'][0]['id']}"

    assert (await client.get(url, headers=b.auth)).status_code == 404
    assert (await client.get("/clients?inclure_inactifs=true", headers=b.auth)).json() == []
    resp = await client.patch(url, json={"nom_ou_raison_sociale": "Pirate"}, headers=b.auth)
    assert resp.status_code == 404
    assert (await client.patch(url, json={"actif": False}, headers=b.auth)).status_code == 404
    # B ne peut pas rattacher un chantier au client de A...
    resp = await client.post(f"{url}/chantiers", json=CHANTIER, headers=b.auth)
    assert resp.status_code == 404
    # ... ni modifier ou désactiver le chantier de A.
    resp = await client.patch(url_chantier, json={"adresse_chantier": "Ailleurs"}, headers=b.auth)
    assert resp.status_code == 404
    assert (
        await client.patch(url_chantier, json={"actif": False}, headers=b.auth)
    ).status_code == 404
    assert (await client.delete(url, headers=b.auth)).status_code == 405

    assert (await client.get(url, headers=a.auth)).json() == c


async def test_routes_exigent_une_session(client: AsyncClient) -> None:
    assert (await client.get("/clients")).status_code == 401
    corps = {"nom_ou_raison_sociale": "DUPONT Jean", "type_client": "PARTICULIER"}
    assert (await client.post("/clients", json=corps)).status_code == 401
    assert (await client.patch(f"/chantiers/{uuid4()}", json={})).status_code == 401


# ---------------------------------------------------------------------------
# Base : atomicité, isolation, droits, contrat de lecture
# ---------------------------------------------------------------------------


async def _clients_nommes(entreprise_id: UUID, nom: str) -> int:
    async with tenant_transaction(entreprise_id) as s:
        nombre = (
            await s.execute(
                text("SELECT count(*) FROM client WHERE nom_ou_raison_sociale = :n"), {"n": nom}
            )
        ).scalar_one()
    assert isinstance(nombre, int)
    return nombre


async def test_client_et_chantier_crees_ensemble_ou_pas_du_tout(
    deux_entreprises: DeuxEntreprises,
) -> None:
    """Si le chantier est refusé par la base, le client n'est pas créé non plus."""
    a = deux_entreprises.entreprise_a
    nom = f"Atomique {uuid4().hex[:8]}"
    # model_construct contourne la validation Pydantic : c'est ck_chantier_champs qui refuse.
    chantier_invalide = ChantierCreate.model_construct(
        libelle="   ", adresse_chantier="Lyon", notes_acces=None
    )
    with pytest.raises(DBAPIError) as exc:
        async with tenant_transaction(a) as s:
            await service.creer_client(
                s,
                ClientCreate(
                    nom_ou_raison_sociale=nom, type_client="PARTICULIER", chantier=chantier_invalide
                ),
            )
    assert sqlstate(exc.value) == CHECK_VIOLATION
    assert await _clients_nommes(a, nom) == 0


async def test_compteur_de_clients_actifs_sans_plafond_et_cloisonne(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """Accueil E07 : « 48 contacts » compte les clients actifs de l'entreprise seulement."""
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)
    assert (await client.get("/clients/compteur", headers=a.auth)).json() == {"clients": 0}
    premier = await _creer(client, a)
    await _creer(client, a, nom_ou_raison_sociale="MARTIN Paul")
    await _creer(client, a, nom_ou_raison_sociale="Inactif")
    await _creer(client, b)
    resp = await client.patch(f"/clients/{premier['id']}", json={"actif": False}, headers=a.auth)
    assert resp.status_code == 200, resp.text

    assert (await client.get("/clients/compteur", headers=a.auth)).json() == {"clients": 2}
    assert (await client.get("/clients/compteur", headers=b.auth)).json() == {"clients": 1}
    assert (await client.get("/clients/compteur")).status_code == 401


async def test_isolation_base_et_rattachement_refuse(deux_entreprises: DeuxEntreprises) -> None:
    a, b = deux_entreprises.entreprise_a, deux_entreprises.entreprise_b
    client_a = deux_entreprises.client_a
    async with tenant_transaction(a) as s:
        chantier_a = (await service.ajouter_chantier(s, client_a, ChantierCreate(**CHANTIER))).id

    async with tenant_transaction(b) as s:
        for table, ident in (("client", client_a), ("chantier", chantier_a)):
            lus = (
                await s.execute(text(f"SELECT id FROM {table} WHERE id = :id"), {"id": ident})
            ).all()
            assert lus == [], table
        maj = await s.execute(
            text("UPDATE client SET nom_ou_raison_sociale = 'Pirate' WHERE id = :id"),
            {"id": client_a},
        )
        assert _lignes_modifiees(maj) == 0
        maj = await s.execute(
            text("UPDATE chantier SET adresse_chantier = 'Ailleurs' WHERE id = :id"),
            {"id": chantier_a},
        )
        assert _lignes_modifiees(maj) == 0
        # Le contrat et le service ne voient rien de A.
        assert await contrat.trouver_client_actif(s, client_a) is None
        assert await contrat.trouver_chantier_actif(s, chantier_a) is None

    # B rattache un chantier au client de A : refusé par fk_chantier_client (client_id,
    # entreprise_id), y compris en SQL direct qui contourne le contrôle du service.
    with pytest.raises(DBAPIError) as exc:
        async with tenant_transaction(b) as s:
            await s.execute(
                text(
                    "INSERT INTO chantier (entreprise_id, client_id, libelle, adresse_chantier) "
                    "VALUES (app_entreprise_id(), :c, 'Intrus', 'Lyon')"
                ),
                {"c": client_a},
            )
    assert sqlstate(exc.value) == FOREIGN_KEY_VIOLATION

    # B crée un client au nom de A : refusé par le WITH CHECK de la politique RLS.
    with pytest.raises(DBAPIError) as exc:
        async with tenant_transaction(b) as s:
            await s.execute(
                text(
                    "INSERT INTO client (entreprise_id, nom_ou_raison_sociale, type_client) "
                    "VALUES (:a, 'Intrus', 'PARTICULIER')"
                ),
                {"a": a},
            )
    assert sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE

    # Aucune suppression, même de ses propres lignes (DELETE retiré à app_user).
    for contexte in (a, b):
        for table, ident in (("chantier", chantier_a), ("client", client_a)):
            with pytest.raises(DBAPIError) as exc:
                async with tenant_transaction(contexte) as s:
                    await s.execute(text(f"DELETE FROM {table} WHERE id = :id"), {"id": ident})
            assert sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE, table

    async with tenant_transaction(a) as s:
        fiche = await service.lire_client(s, client_a)
        assert [ch.id for ch in fiche.chantiers] == [chantier_a]


async def test_contrat_ne_rend_que_des_fiches_actives_immuables(
    deux_entreprises: DeuxEntreprises,
) -> None:
    a = deux_entreprises.entreprise_a
    async with tenant_transaction(a) as s:
        cree = await service.creer_client(
            s,
            ClientCreate(
                nom_ou_raison_sociale="SARL Martin",
                type_client="PRO",
                siret="12345678900012",
                adresse_facturation="1 quai du Rhône, 69002 Lyon",
                chantier=ChantierCreate(**CHANTIER),
            ),
        )
        chantier_id = cree.chantiers[0].id

        trouve = await contrat.trouver_client_actif(s, cree.id)
        assert type(trouve) is contrat.ClientDevis  # dataclass du contrat, pas une ligne SQL
        assert (trouve.type_client, trouve.siret) == ("PRO", "12345678900012")
        with pytest.raises(dataclasses.FrozenInstanceError):
            trouve.siret = None  # type: ignore[misc]  # vérifie l'immuabilité
        chantier = await contrat.trouver_chantier_actif(s, chantier_id)
        assert type(chantier) is contrat.ChantierDevis
        assert (chantier.client_id, chantier.libelle) == (cree.id, "Salle de bain")

        await service.modifier_chantier(s, chantier_id, ChantierUpdate(actif=False))
        await service.modifier_client(s, cree.id, ClientUpdate(actif=False))
        assert await contrat.trouver_chantier_actif(s, chantier_id) is None
        assert await contrat.trouver_client_actif(s, cree.id) is None
        assert await contrat.trouver_client_actif(s, uuid4()) is None
