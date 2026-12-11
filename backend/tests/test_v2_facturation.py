"""Tests V2 : facturation (US-39), Factur-X EN 16931 / PDF-A3 & PDP partenaire (US-41)."""

import io
import xml.etree.ElementTree as ET
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from httpx import AsyncClient
from pypdf import PdfReader

from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m5_devis import LIBRE, _client, _compte_pret, _devis, _liste, _ok


async def test_cycle_facturation_calculs_decimal_numerotation_reglements_et_avoir(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-39 : acompte, émission F-AAAA-NNN, immutabilité, règlements et avoir AV-AAAA-NNN."""
    compte = await _compte_pret(client, outbox, registre)
    autre = await _compte_pret(client, outbox, registre)
    annee = datetime.now(ZoneInfo("Europe/Paris")).year

    cl = await _client(client, compte, email="facture-client@rudder-tests.example.com")
    devis = await _devis(
        client,
        compte,
        client_id=cl["id"],
        objet="Installation électrique",
        lignes=[{**LIBRE, "designation": "Tableau électrique", "prix_unitaire_ht": "1000.00"}],
    )
    devis = await _ok(await client.post(f"/devis/{devis['id']}/valider", headers=compte.auth))
    await _ok(
        await client.post(
            f"/devis/{devis['id']}/envoyer",
            json={"canal": "LIEN_PARTAGE"},
            headers=compte.auth,
        )
    )
    await _ok(await client.post(f"/devis/{devis['id']}/accepter", headers=compte.auth))

    # Création depuis devis d'une facture d'acompte à 30% -> 300 HT / 360 TTC (TVA 20%).
    fac = await _ok(
        await client.post(
            f"/factures/depuis-devis/{devis['id']}",
            json={"type_facture": "ACOMPTE", "pourcentage_acompte": "30"},
            headers=compte.auth,
        ),
        201,
    )
    assert fac["statut"] == "BROUILLON"
    assert Decimal(fac["total_ht"]) == Decimal("300.00")
    assert Decimal(fac["total_tva"]) == Decimal("60.00")
    assert Decimal(fac["total_ttc"]) == Decimal("360.00")

    # Émission officielle -> numéro continu F-AAAA-001 et immutabilité.
    fac = await _ok(await client.post(f"/factures/{fac['id']}/emettre", headers=compte.auth))
    assert fac["statut"] == "EMISE"
    assert fac["numero"] == f"F-{annee}-001"
    assert (
        await client.patch(
            f"/factures/{fac['id']}", json={"objet": "Modif interdite"}, headers=compte.auth
        )
    ).status_code == 409

    # Envoi email avec Factur-X en pièce jointe.
    fac = await _ok(
        await client.post(
            f"/factures/{fac['id']}/envoyer",
            json={},
            headers=compte.auth,
        )
    )
    assert fac["statut"] == "ENVOYEE"

    # Paiement partiel 100.00 puis solde 260.00.
    fac = await _ok(
        await client.post(
            f"/factures/{fac['id']}/reglements",
            json={"montant_ttc": "100.00", "mode_reglement": "VIREMENT", "reference": "VIR-1"},
            headers=compte.auth,
        ),
    )
    assert fac["statut"] == "PAYEE_PARTIELLEMENT"
    assert Decimal(fac["reste_a_payer_ttc"]) == Decimal("260.00")

    fac = await _ok(
        await client.post(
            f"/factures/{fac['id']}/reglements",
            json={"montant_ttc": "260.00", "mode_reglement": "CB"},
            headers=compte.auth,
        ),
    )
    assert fac["statut"] == "PAYEE"
    assert Decimal(fac["reste_a_payer_ttc"]) == Decimal("0.00")

    # Facture manuelle + émission -> F-AAAA-002 + avoir AV-AAAA-001.
    fac2 = await _ok(
        await client.post(
            "/factures",
            json={
                "client_id": cl["id"],
                "type_facture": "FINALE",
                "objet": "Dépannage urgence",
                "lignes": [
                    {
                        "designation": "Intervention",
                        "type_ligne": "MAIN_OEUVRE",
                        "unite": "HEURE",
                        "quantite": "2",
                        "prix_unitaire_ht": "60.00",
                        "taux_tva": "10.00",
                    }
                ],
            },
            headers=compte.auth,
        ),
        201,
    )
    fac2 = await _ok(await client.post(f"/factures/{fac2['id']}/emettre", headers=compte.auth))
    assert fac2["numero"] == f"F-{annee}-002"
    assert Decimal(fac2["total_ttc"]) == Decimal("132.00")

    avoir = await _ok(await client.post(f"/factures/{fac2['id']}/avoir", headers=compte.auth), 201)
    assert avoir["type_facture"] == "AVOIR"
    assert avoir["facture_origine_id"] == fac2["id"]
    assert avoir["statut"] == "BROUILLON"
    assert avoir["numero"] is None
    avoir = await _ok(await client.post(f"/factures/{avoir['id']}/emettre", headers=compte.auth))
    assert avoir["numero"] == f"AV-{annee}-001"
    assert Decimal(avoir["total_ttc"]) == Decimal("132.00")

    # Compteurs & isolation RLS.
    compteurs = await _ok(await client.get("/factures/compteurs", headers=compte.auth))
    assert compteurs["nb_emises"] >= 2
    assert Decimal(compteurs["ca_encaisse_ttc"]) == Decimal("360.00")

    assert (await client.get(f"/factures/{fac['id']}", headers=autre.auth)).status_code == 404
    assert len(await _liste(await client.get("/factures", headers=autre.auth))) == 0


async def test_facturx_pdfa3_xml_cii_et_pdp_partenaire(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-41 : génération XML CII EN 16931, PDF/A-3 embarquant factur-x.xml, dépôt & sync PDP."""
    compte = await _compte_pret(client, outbox, registre)
    await _ok(
        await client.patch(
            "/entreprise",
            json={"pdp_active": True, "pdp_identifiant_tiers": "PDP-RUDDER-001"},
            headers=compte.auth,
        )
    )
    cl = await _client(client, compte, email="pdp@rudder-tests.example.com")

    fac = await _ok(
        await client.post(
            "/factures",
            json={
                "client_id": cl["id"],
                "type_facture": "FINALE",
                "objet": "Rénovation toiture",
                "lignes": [
                    {
                        "designation": "Tuiles terre cuite",
                        "type_ligne": "FOURNITURE",
                        "unite": "M2",
                        "quantite": "10",
                        "prix_unitaire_ht": "45.50",
                        "taux_tva": "20.00",
                    }
                ],
            },
            headers=compte.auth,
        ),
        201,
    )
    fac = await _ok(await client.post(f"/factures/{fac['id']}/emettre", headers=compte.auth))

    # XML CII EN 16931 bien formé.
    resp_xml = await client.get(f"/factures/{fac['id']}/xml", headers=compte.auth)
    assert resp_xml.status_code == 200
    assert "xml" in resp_xml.headers["content-type"]
    racine = ET.fromstring(resp_xml.content)
    assert racine.tag.endswith("CrossIndustryInvoice")
    assert fac["numero"].encode("utf-8") in resp_xml.content
    assert b"546.00" in resp_xml.content  # 455 HT + 91 TVA = 546 TTC

    # PDF Factur-X contenant factur-x.xml en pièce jointe.
    resp_pdf = await client.get(f"/factures/{fac['id']}/pdf", headers=compte.auth)
    assert resp_pdf.status_code == 200
    assert resp_pdf.headers["content-type"] == "application/pdf"
    lecteur = PdfReader(io.BytesIO(resp_pdf.content))
    noms_pj = [att.name for att in lecteur.attachment_list]
    assert "factur-x.xml" in noms_pj

    # Transmission & synchronisation auprès du connecteur PDP partenaire (simulateur).
    deposee = await _ok(
        await client.post(f"/factures/{fac['id']}/transmettre-pdp", headers=compte.auth)
    )
    assert deposee["pdp_statut"] == "DEPOSEE"
    assert deposee["pdp_reference"]

    synchro = await _ok(
        await client.post(f"/factures/{fac['id']}/synchroniser-pdp", headers=compte.auth)
    )
    assert synchro["pdp_statut"] in ("DEPOSEE", "ACCEPTEE_PDP", "ENCAISSEE")
