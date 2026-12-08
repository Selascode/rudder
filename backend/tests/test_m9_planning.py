"""m9_planning : CRUD interventions, compteur du jour et isolation RLS (RG_06)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from httpx import AsyncClient

from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import _compte_verifie

PARIS = ZoneInfo("Europe/Paris")


async def test_planning_crud_compteur_et_rls(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)

    # Compteur initial vide.
    r0 = await client.get("/interventions/compteur-jour", headers=a.auth)
    assert r0.status_code == 200
    assert r0.json() == {"aujourd_hui": 0}

    # Client + chantier pour A.
    r_cli = await client.post(
        "/clients",
        headers=a.auth,
        json={
            "nom_ou_raison_sociale": "MARTIN Paul",
            "type_client": "PARTICULIER",
            "adresse_facturation": "12 rue des Lilas, 69003 Lyon",
            "chantier": {
                "libelle": "Salle de bain",
                "adresse_chantier": "14 avenue Jean Jaurès, 69007 Lyon",
            },
        },
    )
    assert r_cli.status_code == 201, r_cli.text
    cli = r_cli.json()
    chantier_id = cli["chantiers"][0]["id"]

    maintenant = datetime.now(PARIS).replace(hour=10, minute=0, second=0, microsecond=0)
    debut_jour = maintenant
    fin_jour = debut_jour + timedelta(hours=2)
    demain = debut_jour + timedelta(days=1)

    # Date de fin <= début refusée (422).
    bad = await client.post(
        "/interventions",
        headers=a.auth,
        json={
            "titre": "Pose carrelage",
            "date_debut": fin_jour.isoformat(),
            "date_fin": debut_jour.isoformat(),
        },
    )
    assert bad.status_code == 422

    # Création aujourd'hui liée au chantier.
    r1 = await client.post(
        "/interventions",
        headers=a.auth,
        json={
            "titre": "Pose carrelage SDB",
            "date_debut": debut_jour.isoformat(),
            "date_fin": fin_jour.isoformat(),
            "client_id": cli["id"],
            "chantier_id": chantier_id,
            "notes": "Code portail 1234",
        },
    )
    assert r1.status_code == 201, r1.text
    i1 = r1.json()
    assert i1["client_nom"] == "MARTIN Paul"
    assert i1["chantier_libelle"] == "Salle de bain"
    assert i1["chantier_adresse"] == "14 avenue Jean Jaurès, 69007 Lyon"
    assert i1["statut"] == "PLANIFIEE"

    # Création demain sans client.
    r2 = await client.post(
        "/interventions",
        headers=a.auth,
        json={
            "titre": "Relevé de cotes",
            "date_debut": demain.isoformat(),
            "date_fin": (demain + timedelta(hours=1)).isoformat(),
        },
    )
    assert r2.status_code == 201
    i2 = r2.json()

    # Compteur du jour = 1 (demain ne compte pas).
    assert (await client.get("/interventions/compteur-jour", headers=a.auth)).json() == {
        "aujourd_hui": 1
    }

    # Liste complète et filtrée par plage.
    toutes = (await client.get("/interventions", headers=a.auth)).json()
    assert [x["id"] for x in toutes] == [i1["id"], i2["id"]]

    plage = (
        await client.get(
            "/interventions",
            headers=a.auth,
            params={
                "du": (debut_jour - timedelta(hours=1)).isoformat(),
                "au": (fin_jour + timedelta(hours=1)).isoformat(),
            },
        )
    ).json()
    assert [x["id"] for x in plage] == [i1["id"]]

    # Export iCalendar (.ics) pour Google Agenda / Apple Calendar : A voit les siens, B vide.
    r_ics = await client.get("/interventions/calendrier.ics", headers=a.auth)
    assert r_ics.status_code == 200
    assert r_ics.headers["content-type"].startswith("text/calendar")
    assert "BEGIN:VCALENDAR" in r_ics.text
    assert "SUMMARY:Pose carrelage SDB" in r_ics.text
    assert "LOCATION:14 avenue Jean Jaurès\\, 69007 Lyon" in r_ics.text

    r_ics_b = await client.get("/interventions/calendrier.ics", headers=b.auth)
    assert r_ics_b.status_code == 200
    assert "BEGIN:VEVENT" not in r_ics_b.text

    # Annulation : retirée du compteur du jour et de l'export .ics.
    rm = await client.patch(
        f"/interventions/{i1['id']}", headers=a.auth, json={"statut": "ANNULEE"}
    )
    assert rm.status_code == 200
    assert rm.json()["statut"] == "ANNULEE"
    assert (await client.get("/interventions/compteur-jour", headers=a.auth)).json() == {
        "aujourd_hui": 0
    }

    # Isolation RLS : B ne voit rien et ne peut ni modifier ni supprimer les interventions de A.
    assert (await client.get("/interventions", headers=b.auth)).json() == []
    assert (await client.get("/interventions/compteur-jour", headers=b.auth)).json() == {
        "aujourd_hui": 0
    }
    assert (
        await client.patch(f"/interventions/{i1['id']}", headers=b.auth, json={"titre": "Vol"})
    ).status_code == 404
    assert (await client.delete(f"/interventions/{i1['id']}", headers=b.auth)).status_code == 404

    # Suppression par A.
    assert (await client.delete(f"/interventions/{i1['id']}", headers=a.auth)).status_code == 204
    assert (await client.delete(f"/interventions/{i1['id']}", headers=a.auth)).status_code == 404

    # Sans session : 401.
    assert (await client.get("/interventions")).status_code == 401
