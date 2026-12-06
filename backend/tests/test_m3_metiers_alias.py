"""m3_catalogue : catalogues de départ par métier (US-26) et alias vocaux (US-27).

Vérifie :
* RG_02 : aucune prestation de catalogue type ne contient de prix inventé ;
* idempotence du chargement par métier (les prix existants de l'artisan sont préservés) ;
* filtrage par métier (`GET /prestations?metier=...`) et isolation RLS (RG_06) ;
* création, modification, effacement et conflits (409) des alias vocaux ;
* recherche par alias (sans accents) et rapprochement IA (`contrat.contexte_extraction`,
  `contrat.rapprocher`) ;
* routes back-office B02 (`GET /admin/catalogue/metiers`,
  `POST /admin/pilotes/{id}/catalogue-metier`) et journalisation sans contenu métier.
"""

from uuid import UUID, uuid4

from httpx import AsyncClient

from app.core.database import tenant_transaction
from app.modules.m3_catalogue import contrat as m3_contrat
from app.modules.m3_catalogue.metiers import CATALOGUES_METIERS
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import _compte_verifie
from tests.test_m7_backoffice import MembreTest, _journal, bo, membre  # noqa: F401


async def test_catalogues_metiers_rg02_idempotence_et_filtre(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-26 : liste des métiers, chargement sans prix (RG_02), idempotence et filtre."""
    compte = await _compte_verifie(client, outbox, registre)
    autre = await _compte_verifie(client, outbox, registre)

    # Liste des 7 métiers disponibles.
    resp = await client.get("/catalogue/metiers", headers=compte.auth)
    assert resp.status_code == 200, resp.text
    metiers = resp.json()
    codes = [m["code"] for m in metiers]
    assert set(codes) == set(CATALOGUES_METIERS.keys())
    assert all(m["nb_prestations"] >= 8 and len(m["exemples"]) == 3 for m in metiers)

    # Chargement du catalogue Plomberie.
    nb_attendu = len(CATALOGUES_METIERS["PLOMBERIE"].prestations)
    resp = await client.post("/catalogue/metiers/PLOMBERIE", headers=compte.auth)
    assert resp.status_code == 200, resp.text
    res = resp.json()
    assert res == {
        "metier": "PLOMBERIE",
        "libelle": "Plomberie / Chauffage",
        "nb_ajoutees": nb_attendu,
        "nb_deja_presentes": 0,
    }

    # RG_02 : toutes les prestations chargées ont prix_unitaire_ht=None et prix_a_confirmer=True.
    liste = (await client.get("/prestations", headers=compte.auth)).json()
    assert len(liste) == nb_attendu
    assert all(p["prix_unitaire_ht"] is None and p["prix_a_confirmer"] is True for p in liste)
    assert all(p["metier"] == "PLOMBERIE" for p in liste)

    # L'artisan renseigne son propre tarif sur le chauffe-eau.
    chauffe_eau = next(p for p in liste if "chauffe-eau" in p["designation"].lower())
    assert "cumulus" in chauffe_eau["alias"]
    maj = await client.patch(
        f"/prestations/{chauffe_eau['id']}",
        json={"prix_unitaire_ht": "420.00"},
        headers=compte.auth,
    )
    assert maj.status_code == 200, maj.text
    assert maj.json()["prix_unitaire_ht"] == "420.00"

    # Recharger le même catalogue est idempotent et NE TOUCHE PAS au prix déjà saisi.
    resp = await client.post("/catalogue/metiers/PLOMBERIE", headers=compte.auth)
    assert resp.status_code == 200
    assert resp.json()["nb_ajoutees"] == 0
    assert resp.json()["nb_deja_presentes"] == nb_attendu
    relu = (await client.get(f"/prestations/{chauffe_eau['id']}", headers=compte.auth)).json()
    assert relu["prix_unitaire_ht"] == "420.00"
    assert relu["prix_a_confirmer"] is False

    # Filtre par métier (PLOMBERIE vs ELECTRICITE).
    await client.post("/catalogue/metiers/ELECTRICITE", headers=compte.auth)
    plomb = (await client.get("/prestations?metier=PLOMBERIE", headers=compte.auth)).json()
    elec = (await client.get("/prestations?metier=ELECTRICITE", headers=compte.auth)).json()
    assert len(plomb) == nb_attendu
    assert len(elec) == len(CATALOGUES_METIERS["ELECTRICITE"].prestations)
    assert all(p["metier"] == "ELECTRICITE" for p in elec)

    # Isolation RLS (RG_06) : l'autre entreprise a un catalogue vide.
    assert (await client.get("/prestations", headers=autre.auth)).json() == []


async def test_alias_vocaux_crud_conflits_recherche_et_ia(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-27 : CRUD des alias, unicité par entreprise, recherche sans accents et contrat IA."""
    compte = await _compte_verifie(client, outbox, registre)
    autre = await _compte_verifie(client, outbox, registre)

    # Création avec métier et alias (dédoublonnage insensible à la casse).
    resp = await client.post(
        "/prestations",
        json={
            "designation": "Pose de faïence murale",
            "type_ligne": "MAIN_OEUVRE",
            "unite": "M2",
            "prix_unitaire_ht": "55.00",
            "metier": "CARRELAGE",
            "alias": ["faïence", "Carrelage mural", "FAÏENCE"],
        },
        headers=compte.auth,
    )
    assert resp.status_code == 201, resp.text
    p1 = resp.json()
    assert p1["metier"] == "CARRELAGE"
    assert p1["alias"] == ["Carrelage mural", "faïence"]

    # Recherche par alias (insensible à la casse et aux accents).
    trouve = (await client.get("/prestations?q=faience", headers=compte.auth)).json()
    assert [p["id"] for p in trouve] == [p1["id"]]
    trouve2 = (await client.get("/prestations?q=mural", headers=compte.auth)).json()
    assert [p["id"] for p in trouve2] == [p1["id"]]

    # Doublon d'alias sur une seconde prestation de la même entreprise -> 409.
    conflit = await client.post(
        "/prestations",
        json={
            "designation": "Pose de crédence cuisine",
            "type_ligne": "MAIN_OEUVRE",
            "unite": "M2",
            "alias": ["Faïence"],
        },
        headers=compte.auth,
    )
    assert conflit.status_code == 409, conflit.text

    # Même alias dans une autre entreprise -> autorisé (unicité par tenant).
    ok_autre = await client.post(
        "/prestations",
        json={
            "designation": "Faïence salle de bain",
            "type_ligne": "MAIN_OEUVRE",
            "unite": "M2",
            "alias": ["faïence"],
        },
        headers=autre.auth,
    )
    assert ok_autre.status_code == 201, ok_autre.text

    # Contrat m3 pour le worker IA : alias exposés sans prix, rapprochement par alias exact.
    async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
        ctx = await m3_contrat.contexte_extraction(s)
        assert len(ctx) == 1
        assert ctx[0].designation == "Pose de faïence murale"
        assert set(ctx[0].alias) == {"Carrelage mural", "faïence"}
        rapproches = await m3_contrat.rapprocher(s, ["faience", "carrelage mural"])
        assert rapproches == {
            "faience": UUID(p1["id"]),
            "carrelage mural": UUID(p1["id"]),
        }

    # PATCH sans `alias` ne touche pas aux alias existants ; PATCH metier=None efface le métier.
    maj = await client.patch(
        f"/prestations/{p1['id']}",
        json={"metier": None},
        headers=compte.auth,
    )
    assert maj.status_code == 200
    assert maj.json()["metier"] is None
    assert maj.json()["alias"] == ["Carrelage mural", "faïence"]

    # PATCH avec `alias` remplace, puis `alias: []` efface.
    maj2 = await client.patch(
        f"/prestations/{p1['id']}",
        json={"alias": ["carreaux muraux"]},
        headers=compte.auth,
    )
    assert maj2.status_code == 200
    assert maj2.json()["alias"] == ["carreaux muraux"]

    maj3 = await client.patch(
        f"/prestations/{p1['id']}",
        json={"alias": []},
        headers=compte.auth,
    )
    assert maj3.status_code == 200
    assert maj3.json()["alias"] == []


async def test_backoffice_catalogue_metier_b02(
    bo: AsyncClient,  # noqa: F811
    membre: MembreTest,  # noqa: F811
    registre: RegistreComptes,
) -> None:
    """US-26 / B02 : l'équipe peut charger un catalogue métier sur un pilote et c'est journalisé."""
    resp = await bo.get("/admin/catalogue/metiers", headers=membre.auth)
    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == len(CATALOGUES_METIERS)

    # Création d'un pilote (étape 1-2 B02).
    email = f"pilote-metier-{uuid4().hex[:8]}@rudder-tests.example.com"
    cree = await bo.post(
        "/admin/pilotes",
        json={"email": email, "prenom": "Marc", "entreprise": {"nom_commercial": "Placo Express"}},
        headers=membre.auth,
    )
    assert cree.status_code == 201, cree.text
    eid = cree.json()["pilote"]["entreprise_id"]
    registre.entreprises.append(eid)

    # Chargement du catalogue Plâtrerie sur le pilote.
    nb_attendu = len(CATALOGUES_METIERS["PLATRERIE"].prestations)
    charge = await bo.post(
        f"/admin/pilotes/{eid}/catalogue-metier",
        json={"metier": "PLATRERIE"},
        headers=membre.auth,
    )
    assert charge.status_code == 200, charge.text
    assert charge.json() == {
        "metier": "PLATRERIE",
        "libelle": "Plâtrerie / Isolation",
        "nb_ajoutees": nb_attendu,
        "nb_deja_presentes": 0,
    }

    # La fiche pilote reflète le nombre de prestations créées.
    fiche = (await bo.get(f"/admin/pilotes/{eid}", headers=membre.auth)).json()
    assert fiche["nb_prestations"] == nb_attendu

    # Journalisé avec uniquement le code métier et les compteurs (pas de contenu métier).
    entrees = [e for e in await _journal(eid) if e["action"] == "CATALOGUE_METIER_PILOTE"]
    assert len(entrees) == 1
    assert entrees[0]["details"] == {
        "metier": "PLATRERIE",
        "nb_ajoutees": nb_attendu,
        "nb_deja_presentes": 0,
    }

    # Pilote introuvable -> 404.
    inconnu = await bo.post(
        f"/admin/pilotes/{uuid4()}/catalogue-metier",
        json={"metier": "PLATRERIE"},
        headers=membre.auth,
    )
    assert inconnu.status_code == 404
