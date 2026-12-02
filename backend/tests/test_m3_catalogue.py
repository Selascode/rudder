"""m3_catalogue : prestations (US-24, US-25), RG_02, RG_03, isolation RLS (RG_06).

API : création, lecture, recherche, modification, désactivation, doublons, validation.
Base : isolation A/B, absence de DELETE, contrat de lecture pour m5, devis validé intact.
"""

import dataclasses
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.database import DbRole, get_sessionmaker, tenant_transaction
from app.core.erreurs_sql import sqlstate
from app.modules.m3_catalogue import contrat, service
from app.modules.m3_catalogue.schemas import PrestationCreate, PrestationUpdate
from tests.conftest import DeuxEntreprises, OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import Compte, _compte_verifie
from tests.test_m1_entreprise_champs import _lignes_modifiees, _modifier, _profil_complet_franchise

INSUFFICIENT_PRIVILEGE = "42501"


async def _creer(client: AsyncClient, compte: Compte, **champs: object) -> dict[str, Any]:
    corps = {"designation": "Pose de carrelage", "type_ligne": "MAIN_OEUVRE", "unite": "M2"}
    resp = await client.post("/prestations", json={**corps, **champs}, headers=compte.auth)
    assert resp.status_code == 201, resp.text
    donnees: dict[str, Any] = resp.json()
    return donnees


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


async def test_creer_lire_modifier_une_prestation(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    p = await _creer(client, compte, prix_unitaire_ht="45.5")
    assert p["prix_unitaire_ht"] == "45.50"  # Decimal sérialisé en texte (RG_03)
    assert p["prix_a_confirmer"] is False
    assert p["actif"] is True

    lu = (await client.get(f"/prestations/{p['id']}", headers=compte.auth)).json()
    assert lu == p

    resp = await client.patch(
        f"/prestations/{p['id']}",
        json={"designation": "Pose de faïence", "unite": "ML", "prix_unitaire_ht": "52"},
        headers=compte.auth,
    )
    assert resp.status_code == 200, resp.text
    assert (resp.json()["designation"], resp.json()["unite"]) == ("Pose de faïence", "ML")
    assert resp.json()["prix_unitaire_ht"] == "52.00"


async def test_prix_absent_reste_a_renseigner(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """RG_02 : sans prix, aucune valeur n'est inventée ; prix_a_confirmer suit le prix."""
    compte = await _compte_verifie(client, outbox, registre)
    p = await _creer(client, compte, type_ligne="FORFAIT", unite="FORFAIT")
    assert (p["prix_unitaire_ht"], p["prix_a_confirmer"]) == (None, True)

    resp = await client.patch(
        f"/prestations/{p['id']}", json={"prix_unitaire_ht": "120.00"}, headers=compte.auth
    )
    assert (resp.json()["prix_unitaire_ht"], resp.json()["prix_a_confirmer"]) == ("120.00", False)

    resp = await client.patch(
        f"/prestations/{p['id']}", json={"prix_unitaire_ht": None}, headers=compte.auth
    )
    assert (resp.json()["prix_unitaire_ht"], resp.json()["prix_a_confirmer"]) == (None, True)


async def test_liste_recherche_et_desactivation(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    carrelage = await _creer(client, compte, designation="Pose de carrelage")
    await _creer(client, compte, designation="Isolation des combles", unite="M2")
    await _creer(client, compte, designation="Taux 100%_réel", unite="UNITE")

    noms = [
        p["designation"] for p in (await client.get("/prestations", headers=compte.auth)).json()
    ]
    assert noms == ["Isolation des combles", "Pose de carrelage", "Taux 100%_réel"]

    trouve = (await client.get("/prestations?q=CARREL", headers=compte.auth)).json()
    assert [p["designation"] for p in trouve] == ["Pose de carrelage"]
    # % et _ sont cherchés comme du texte, pas comme des jokers SQL.
    trouve = (await client.get("/prestations", params={"q": "%_"}, headers=compte.auth)).json()
    assert [p["designation"] for p in trouve] == ["Taux 100%_réel"]

    # US-24 : « supprimer » = désactiver.
    resp = await client.patch(
        f"/prestations/{carrelage['id']}", json={"actif": False}, headers=compte.auth
    )
    assert resp.status_code == 200 and resp.json()["actif"] is False
    actives = (await client.get("/prestations", headers=compte.auth)).json()
    assert carrelage["id"] not in [p["id"] for p in actives]
    toutes = (await client.get("/prestations?inclure_inactives=true", headers=compte.auth)).json()
    assert carrelage["id"] in [p["id"] for p in toutes]

    # Aucune route de suppression (le MPD retire DELETE à app_user).
    resp = await client.delete(f"/prestations/{carrelage['id']}", headers=compte.auth)
    assert resp.status_code == 405


async def test_doublon_de_designation_active(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """uq_cat_designation_actif : désignation unique parmi les prestations actives, sans
    tenir compte de la casse ni des espaces de bord."""
    compte = await _compte_verifie(client, outbox, registre)
    premiere = await _creer(client, compte, designation="Pose de carrelage")

    resp = await client.post(
        "/prestations",
        json={"designation": "  pose de CARRELAGE ", "type_ligne": "FOURNITURE", "unite": "M2"},
        headers=compte.auth,
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Une prestation active porte déjà cette désignation"

    # Désactivée, la première libère la désignation...
    await client.patch(f"/prestations/{premiere['id']}", json={"actif": False}, headers=compte.auth)
    seconde = await _creer(client, compte, designation="Pose de carrelage")
    # ... et ne peut plus être réactivée tant que la seconde est active.
    resp = await client.patch(
        f"/prestations/{premiere['id']}", json={"actif": True}, headers=compte.auth
    )
    assert resp.status_code == 409
    # Renommer en doublon est refusé de la même façon.
    autre = await _creer(client, compte, designation="Peinture")
    resp = await client.patch(
        f"/prestations/{autre['id']}",
        json={"designation": "POSE DE CARRELAGE"},
        headers=compte.auth,
    )
    assert resp.status_code == 409
    assert seconde["actif"] is True


@pytest.mark.parametrize(
    "surcharge",
    [
        {"prix_unitaire_ht": "-1"},  # prix négatif
        {"prix_unitaire_ht": "-0.01"},
        {"prix_unitaire_ht": 45.5},  # nombre JSON : refusé (RG_03)
        {"prix_unitaire_ht": 45},
        {"prix_unitaire_ht": "45,50"},
        {"prix_unitaire_ht": "1.234"},
        {"prix_unitaire_ht": "123456789"},  # numeric(10,2) : 8 chiffres au plus
        {"prix_unitaire_ht": "1e3"},
        {"prix_unitaire_ht": "NaN"},
        {"unite": "CM"},
        {"unite": "m2"},
        {"type_ligne": "PRESTATION"},
        {"designation": ""},
        {"designation": "   "},
        {"designation": "x" * 256},
        {"prix_a_confirmer": False},  # calculé par le serveur
        {"actif": False},  # pas à la création
        {"entreprise_id": str(uuid4())},
    ],
)
async def test_creation_refuse_les_valeurs_invalides(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    surcharge: dict[str, object],
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    corps = {"designation": "Pose", "type_ligne": "MAIN_OEUVRE", "unite": "M2", **surcharge}
    resp = await client.post("/prestations", json=corps, headers=compte.auth)
    assert resp.status_code == 422, resp.text
    assert (await client.get("/prestations", headers=compte.auth)).json() == []


@pytest.mark.parametrize("manquant", ["designation", "type_ligne", "unite"])
async def test_creation_exige_les_champs_obligatoires(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes, manquant: str
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    corps = {"designation": "Pose", "type_ligne": "MAIN_OEUVRE", "unite": "M2"}
    del corps[manquant]
    resp = await client.post("/prestations", json=corps, headers=compte.auth)
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "corps",
    [
        {"designation": None},
        {"type_ligne": None},
        {"unite": None},
        {"actif": None},
        {"prix_unitaire_ht": "-5"},
        {"prix_a_confirmer": True},
    ],
)
async def test_modification_refuse_les_valeurs_invalides(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    corps: dict[str, object],
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    p = await _creer(client, compte, prix_unitaire_ht="10.00")
    resp = await client.patch(f"/prestations/{p['id']}", json=corps, headers=compte.auth)
    assert resp.status_code == 422, resp.text
    assert (await client.get(f"/prestations/{p['id']}", headers=compte.auth)).json() == p


async def test_isolation_api_entre_deux_entreprises(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)
    p = await _creer(client, a, prix_unitaire_ht="45.00")
    url = f"/prestations/{p['id']}"

    assert (await client.get(url, headers=b.auth)).status_code == 404
    assert (await client.get("/prestations?inclure_inactives=true", headers=b.auth)).json() == []
    resp = await client.patch(url, json={"prix_unitaire_ht": "0.01"}, headers=b.auth)
    assert resp.status_code == 404
    resp = await client.patch(url, json={"actif": False}, headers=b.auth)
    assert resp.status_code == 404
    assert (await client.delete(url, headers=b.auth)).status_code == 405

    assert (await client.get(url, headers=a.auth)).json() == p
    # B peut créer la même désignation : l'unicité est propre à chaque entreprise.
    await _creer(client, b, prix_unitaire_ht="45.00")


async def test_routes_exigent_une_session(client: AsyncClient) -> None:
    assert (await client.get("/prestations")).status_code == 401
    corps = {"designation": "Pose", "type_ligne": "MAIN_OEUVRE", "unite": "M2"}
    assert (await client.post("/prestations", json=corps)).status_code == 401


# ---------------------------------------------------------------------------
# Base : isolation, droits, contrat de lecture
# ---------------------------------------------------------------------------


async def _inserer_prestation(entreprise_id: UUID, actif: bool = True) -> UUID:
    async with tenant_transaction(entreprise_id) as s:
        cree = await service.creer(
            s,
            PrestationCreate(
                designation=f"Prestation {uuid4().hex[:8]}",
                type_ligne="FOURNITURE",
                unite="UNITE",
                prix_unitaire_ht=Decimal("12.30"),
            ),
        )
        if not actif:
            await service.modifier(s, cree.id, PrestationUpdate(actif=False))
    return cree.id


async def test_isolation_base_et_absence_de_delete(deux_entreprises: DeuxEntreprises) -> None:
    a, b = deux_entreprises.entreprise_a, deux_entreprises.entreprise_b
    prestation = await _inserer_prestation(a)

    async with tenant_transaction(b) as s:
        lus = (
            await s.execute(
                text("SELECT id FROM prestation_catalogue WHERE id = :id"), {"id": prestation}
            )
        ).all()
        assert lus == []
        maj = await s.execute(
            text("UPDATE prestation_catalogue SET prix_unitaire_ht = 0 WHERE id = :id"),
            {"id": prestation},
        )
        assert _lignes_modifiees(maj) == 0
        # B ne peut pas créer une prestation au nom de A (WITH CHECK de la politique RLS).
        with pytest.raises(DBAPIError) as exc:
            await s.execute(
                text(
                    "INSERT INTO prestation_catalogue (entreprise_id, designation, type_ligne, "
                    "unite, prix_unitaire_ht) VALUES (:a, 'Intrus', 'FORFAIT', 'FORFAIT', 1)"
                ),
                {"a": a},
            )
        assert sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE

    for contexte in (a, b):  # ni A (sa propre ligne) ni B ne peuvent supprimer
        with pytest.raises(DBAPIError) as exc:
            async with tenant_transaction(contexte) as s:
                await s.execute(
                    text("DELETE FROM prestation_catalogue WHERE id = :id"), {"id": prestation}
                )
        assert sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE

    async with tenant_transaction(a) as s:
        assert (await service.lire(s, prestation)).prix_unitaire_ht == Decimal("12.30")


async def test_contrat_ne_rend_que_des_prestations_actives_immuables(
    deux_entreprises: DeuxEntreprises,
) -> None:
    a, b = deux_entreprises.entreprise_a, deux_entreprises.entreprise_b
    active = await _inserer_prestation(a)
    inactive = await _inserer_prestation(a, actif=False)

    async with tenant_transaction(a) as s:
        trouvee = await contrat.trouver_prestation_active(s, active)
        assert trouvee is not None
        # Une dataclass du contrat, jamais une ligne ORM ou un RowMapping.
        assert type(trouvee) is contrat.PrestationCatalogue
        assert (trouvee.designation[:10], trouvee.prix_unitaire_ht) == (
            "Prestation",
            Decimal("12.30"),
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            trouvee.prix_unitaire_ht = Decimal("0")  # type: ignore[misc]  # vérifie l'immuabilité
        # m5 ne peut ajouter qu'une prestation active.
        assert await contrat.trouver_prestation_active(s, inactive) is None
        assert await contrat.trouver_prestation_active(s, uuid4()) is None

    async with tenant_transaction(b) as s:  # prestation de A vue depuis B
        assert await contrat.trouver_prestation_active(s, active) is None


async def test_desactiver_ou_modifier_une_prestation_ne_touche_pas_un_devis_valide(
    deux_entreprises: DeuxEntreprises,
) -> None:
    """US-24 : la ligne du devis recopie désignation, unité, type et prix ; le devis validé
    est figé. Scénario dans une transaction ANNULÉE (devis validé immuable, audit en ajout
    seul : aucune trace, aucun numéro consommé)."""
    a, client_a = deux_entreprises.entreprise_a, deux_entreprises.client_a
    await _modifier(a, _profil_complet_franchise("A"))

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
            prestation = await service.creer(
                s,
                PrestationCreate(
                    designation="Forfait salle de bain",
                    type_ligne="FORFAIT",
                    unite="FORFAIT",
                    prix_unitaire_ht=Decimal("100.00"),
                ),
            )
            await s.execute(
                text("UPDATE client SET adresse_facturation = 'Lyon' WHERE id = :id"),
                {"id": client_a},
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
                    {"e": a, "d": dossier, "c": client_a},
                )
            ).scalar_one()
            await s.execute(
                text(
                    "INSERT INTO ligne_devis (entreprise_id, devis_id, prestation_catalogue_id, "
                    "ordre, designation, type_ligne, unite, quantite, prix_unitaire_ht, "
                    "taux_tva, total_ligne_ht) VALUES (:e, :d, :p, 1, :des, :type, :unite, 1, "
                    ":prix, 0, 100)"
                ),
                {
                    "e": a,
                    "d": devis,
                    "p": prestation.id,
                    "des": prestation.designation,
                    "type": prestation.type_ligne,
                    "unite": prestation.unite,
                    "prix": prestation.prix_unitaire_ht,
                },
            )
            await s.execute(
                text("UPDATE devis SET statut = 'A_VALIDER' WHERE id = :d"), {"d": devis}
            )
            await s.execute(text("SELECT valider_devis(:d)"), {"d": devis})

            lire_devis = text(
                "SELECT d.statut, d.total_ht::text, d.snapshot_legal::text, l.designation, "
                "l.unite, l.type_ligne, l.prix_unitaire_ht::text, l.prestation_catalogue_id "
                "FROM devis d JOIN ligne_devis l ON l.devis_id = d.id WHERE d.id = :d"
            )
            avant = (await s.execute(lire_devis, {"d": devis})).one()

            # Modification puis désactivation de la prestation : acceptées par le catalogue...
            await service.modifier(
                s,
                prestation.id,
                PrestationUpdate(
                    designation="Forfait salle d'eau", unite="LOT", prix_unitaire_ht=Decimal("999")
                ),
            )
            desactivee = await service.modifier(s, prestation.id, PrestationUpdate(actif=False))
            assert desactivee.actif is False

            # ... sans effet sur le devis validé ni sur sa ligne.
            apres = (await s.execute(lire_devis, {"d": devis})).one()
            assert apres == avant
            assert avant.statut == "VALIDE"
            assert (avant.designation, avant.unite, avant.prix_unitaire_ht) == (
                "Forfait salle de bain",
                "FORFAIT",
                "100.00",
            )
            assert await contrat.trouver_prestation_active(s, prestation.id) is None
        finally:
            await s.rollback()
