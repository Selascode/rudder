"""US-21 (promu en V1) : suggestions d'oublis IA sans prix inventé (RG_02)."""

from uuid import uuid4

from httpx import AsyncClient

from app.modules.m2_ia import worker
from app.modules.m2_ia.fournisseurs import SimulateurExtraction, SimulateurTranscription
from app.modules.m2_ia.fournisseurs.base import Fournisseurs
from app.modules.m2_ia.schemas import Extraction
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import _compte_verifie
from tests.test_m1_consentement import DICTEE
from tests.test_m5_devis import _compte_pret


def test_extraction_ignore_prix_dans_oublis_rg02() -> None:
    """RG_02 : même si un modèle renvoie un prix dans `oublis_possibles`, il est ignoré."""
    ext = Extraction.model_validate(
        {
            "lignes": [{"designation": "Pose carrelage", "quantite": "10"}],
            "oublis_possibles": [
                {
                    "designation": "Ragréage",
                    "motif": "Préparation du support",
                    "unite": "M2",
                    "type_ligne": "MAIN_OEUVRE",
                    "prix_unitaire_ht": "99.99",
                }
            ],
        }
    )
    assert len(ext.oublis_possibles) == 1
    assert not hasattr(ext.oublis_possibles[0], "prix_unitaire_ht")


async def test_us21_worker_ajouter_et_ignorer_oublis_rg02_et_rls(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    autre = await _compte_verifie(client, outbox, registre)
    res_consent = await client.post("/consentements", json=DICTEE, headers=compte.auth)
    assert res_consent.status_code == 201

    # Ajoute « Ragréage » au catalogue avec son propre tarif ; les joints ne sont PAS au catalogue.
    p_ragreage = (
        await client.post(
            "/prestations",
            json={
                "designation": "Ragréage et préparation du support",
                "type_ligne": "MAIN_OEUVRE",
                "unite": "M2",
                "prix_unitaire_ht": "18.50",
            },
            headers=compte.auth,
        )
    ).json()

    # Dépose une saisie sur du carrelage (le simulateur suggère Ragréage + Joints silicone).
    dep = await client.post(
        "/demandes",
        data={
            "idempotency_key": str(uuid4()),
            "type_source": "ECRIT",
            "texte": "20 m2 de pose de carrelage",
        },
        headers=compte.auth,
    )
    assert dep.status_code == 202, dep.text
    did_demande = dep.json()["id"]

    # Traitement par le worker avec le simulateur déterministe.
    sim = Fournisseurs(SimulateurTranscription(), SimulateurExtraction())
    traite = await worker.traiter_une_demande(sim)
    assert traite is not None

    dem = (await client.get(f"/demandes/{did_demande}", headers=compte.auth)).json()
    assert dem["statut"] == "PRET", dem
    devis_id = dem["devis_id"]
    devis = (await client.get(f"/devis/{devis_id}", headers=compte.auth)).json()

    oublis = devis["oublis_possibles"]
    assert len(oublis) == 2
    ragreage = next(o for o in oublis if "Ragréage" in o["designation"])
    joints = next(o for o in oublis if "silicone" in o["designation"].lower())
    assert ragreage["prestation_id"] == p_ragreage["id"]
    assert joints["prestation_id"] is None

    # RLS : une autre entreprise ne peut ni ajouter ni ignorer un oubli.
    assert (
        await client.post(
            f"/devis/{devis_id}/oublis/{ragreage['id']}/ajouter", headers=autre.auth
        )
    ).status_code == 404
    assert (
        await client.delete(f"/devis/{devis_id}/oublis/{joints['id']}", headers=autre.auth)
    ).status_code == 404

    # Ajout en 1 clic de la suggestion rapprochée -> prix du catalogue (18.50), retirée des oublis.
    apres_ajout = await client.post(
        f"/devis/{devis_id}/oublis/{ragreage['id']}/ajouter", headers=compte.auth
    )
    assert apres_ajout.status_code == 200, apres_ajout.text
    d_maj = apres_ajout.json()
    assert len(d_maj["oublis_possibles"]) == 1
    ligne_ragreage = next(lg for lg in d_maj["lignes"] if "Ragréage" in lg["designation"])
    assert ligne_ragreage["prix_unitaire_ht"] == "18.50"
    assert ligne_ragreage["prix_a_renseigner"] is False

    # Ignorer la seconde suggestion -> retirée sans créer de ligne.
    nb_lignes = len(d_maj["lignes"])
    apres_ignore = await client.delete(
        f"/devis/{devis_id}/oublis/{joints['id']}", headers=compte.auth
    )
    assert apres_ignore.status_code == 200, apres_ignore.text
    assert apres_ignore.json()["oublis_possibles"] == []
    assert len(apres_ignore.json()["lignes"]) == nb_lignes
