"""Compléments V1 : compteurs catalogue sans plafond 200, audio US-13, motif de refus US-32,
et montants/taux strictement en texte (RG_03 / OpenAPI)."""

import json
from pathlib import Path
from uuid import uuid4

from httpx import AsyncClient

from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import _compte_verifie
from tests.test_m1_consentement import DICTEE
from tests.test_m5_devis import _client, _compte_pret, _devis_valide, _marquer_envoye

_WAV_MIN = (
    b"RIFF$\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
    b"\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
)


async def test_compteurs_catalogue_sans_plafond_et_rls(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    autre = await _compte_verifie(client, outbox, registre)

    r0 = (await client.get("/catalogue/compteurs", headers=compte.auth)).json()
    assert r0 == {"total_actives": 0, "par_metier": {}}

    await client.post("/catalogue/metiers/PLOMBERIE", headers=compte.auth)
    await client.post(
        "/prestations",
        json={"designation": "Prestation diverse", "type_ligne": "FORFAIT", "unite": "FORFAIT"},
        headers=compte.auth,
    )
    r1 = (await client.get("/catalogue/compteurs", headers=compte.auth)).json()
    assert r1["total_actives"] == r1["par_metier"]["PLOMBERIE"] + 1
    assert r1["par_metier"]["PLOMBERIE"] >= 8

    # RLS : l'autre entreprise reste à 0.
    assert (await client.get("/catalogue/compteurs", headers=autre.auth)).json() == {
        "total_actives": 0,
        "par_metier": {},
    }


async def test_us13_lecture_audio_dictee_et_rls(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    autre = await _compte_verifie(client, outbox, registre)
    resp_c = await client.post("/consentements", json=DICTEE, headers=compte.auth)
    assert resp_c.status_code == 201

    # Dépôt vocal WAV minimal.
    dep = await client.post(
        "/demandes",
        data={"idempotency_key": str(uuid4()), "type_source": "VOCAL", "duree_secondes": "4"},
        files={"fichier": ("dictee.wav", _WAV_MIN, "audio/wav")},
        headers=compte.auth,
    )
    assert dep.status_code == 202, dep.text
    did = dep.json()["id"]

    # Lecture de l'audio par le propriétaire -> 200 audio/wav.
    ecoute = await client.get(f"/demandes/{did}/audio", headers=compte.auth)
    assert ecoute.status_code == 200
    assert ecoute.headers["content-type"] == "audio/wav"
    assert ecoute.content == _WAV_MIN

    # Autre entreprise -> 404 (RLS).
    assert (await client.get(f"/demandes/{did}/audio", headers=autre.auth)).status_code == 404

    # Demande écrite -> pas d'audio (404).
    ecrit = await client.post(
        "/demandes",
        data={"idempotency_key": str(uuid4()), "type_source": "ECRIT", "texte": "10 m2 carrelage"},
        headers=compte.auth,
    )
    assert ecrit.status_code == 202
    assert (
        await client.get(f"/demandes/{ecrit.json()['id']}/audio", headers=compte.auth)
    ).status_code == 404


async def test_us32_motif_refus_client(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    cli = await _client(client, compte)
    devis = await _devis_valide(client, compte, cli["id"])
    did = devis["id"]
    await _marquer_envoye(compte, did)

    # Motif interdit avant passage en REFUSE.
    avant = await client.patch(
        f"/devis/{did}/motif-refus",
        json={"motif_refus": "Trop cher"},
        headers=compte.auth,
    )
    assert avant.status_code == 409

    # Refus avec motif initial.
    refus = await client.post(
        f"/devis/{did}/refuser",
        json={"motif_refus": "Budget dépassé"},
        headers=compte.auth,
    )
    assert refus.status_code == 200, refus.text
    assert refus.json()["statut"] == "REFUSE"
    assert refus.json()["motif_refus"] == "Budget dépassé"

    # Mise à jour du motif tant que le devis n'est pas archivé.
    maj = await client.patch(
        f"/devis/{did}/motif-refus",
        json={"motif_refus": "Travaux reportés à l'automne"},
        headers=compte.auth,
    )
    assert maj.status_code == 200
    assert maj.json()["motif_refus"] == "Travaux reportés à l'automne"

    # Une fois archivé, figé (409).
    arch = await client.post(f"/devis/{did}/archiver", headers=compte.auth)
    assert arch.status_code == 200
    apres_arch = await client.patch(
        f"/devis/{did}/motif-refus",
        json={"motif_refus": "Autre"},
        headers=compte.auth,
    )
    assert apres_arch.status_code == 409


async def test_rg03_montants_entreprise_en_texte_et_openapi_string(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """RG_03 : capital_social et taux_tva_defaut refusent les nombres JSON ; OpenAPI = string."""
    compte = await _compte_verifie(client, outbox, registre)

    # Nombres JSON refusés (422).
    r_cap = await client.patch("/entreprise", json={"capital_social": 5000}, headers=compte.auth)
    assert r_cap.status_code == 422
    r_tva = await client.patch("/entreprise", json={"taux_tva_defaut": 20}, headers=compte.auth)
    assert r_tva.status_code == 422

    # Chaînes texte acceptées (200).
    ok = await client.patch(
        "/entreprise",
        json={"capital_social": "5000.00", "regime_tva": "ASSUJETTI", "taux_tva_defaut": "10.00"},
        headers=compte.auth,
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["capital_social"] == "5000.00"
    assert ok.json()["taux_tva_defaut"] == "10.00"


def test_openapi_montants_strictement_texte() -> None:
    """OpenAPI n'annonce jamais `number` sur PrixHT / CapitalSocial / TauxTVA en entrée."""
    spec = json.loads((Path(__file__).resolve().parents[1] / "openapi.json").read_text("utf-8"))
    for schema_nom, champ in (
        ("PrestationCreate", "prix_unitaire_ht"),
        ("EntrepriseUpdate", "capital_social"),
        ("EntrepriseUpdate", "taux_tva_defaut"),
    ):
        prop = spec["components"]["schemas"][schema_nom]["properties"][champ]
        types = {opt.get("type") for opt in prop.get("anyOf", [prop])}
        assert "number" not in types, f"{schema_nom}.{champ} accepte encore number"
        assert "string" in types
