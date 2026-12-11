"""Tests V2 : Stripe Billing 19,99 € HT / 23,99 € TTC, essai 14 j et webhooks (US-49 V2)."""

import hashlib
import hmac
import json
import time
from uuid import uuid4

import pytest
from httpx import AsyncClient
from pydantic import SecretStr

from app.core.config import get_settings
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m5_devis import LIBRE, _client, _compte_pret, _devis, _ok


def _signer_stripe(payload: bytes, secret: str, ts: int | None = None) -> str:
    horodatage = ts if ts is not None else int(time.time())
    mac = hmac.new(
        secret.encode("utf-8"), f"{horodatage}.".encode() + payload, hashlib.sha256
    ).hexdigest()
    return f"t={horodatage},v1={mac}"


async def test_abonnement_essai_simulateur_et_blocages_validation_emission(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-49 V2 : essai 14 j, CB/SEPA, impayé, annulation et blocages devis/facture."""
    compte = await _compte_pret(client, outbox, registre)

    # Lecture état initial (19,99 € HT / 23,99 € TTC, CB/SEPA).
    abo = await _ok(await client.get("/abonnement", headers=compte.auth))
    assert abo["prix_ht_mensuel"] == "19.99"
    assert abo["prix_ttc_mensuel"] == "23.99"
    assert abo["mode"] == "simulateur"

    # Checkout & Portail en mode simulateur local.
    co = await _ok(await client.post("/abonnement/checkout", headers=compte.auth))
    assert co["mode"] == "simulateur"
    assert "sim-checkout" in co["url"]

    portail = await _ok(await client.post("/abonnement/portail", headers=compte.auth))
    assert portail["mode"] == "simulateur"

    # Essai 14 jours autorise la validation d'un devis.
    essai = await _ok(
        await client.post(
            "/abonnement/simuler", json={"action": "DEMARRER_ESSAI"}, headers=compte.auth
        )
    )
    assert essai["statut"] == "ESSAI"
    assert essai["jours_essai_restants"] is not None and essai["jours_essai_restants"] >= 13

    cl = await _client(client, compte, email="abo@rudder-tests.example.com")
    devis = await _devis(
        client, compte, client_id=cl["id"], lignes=[{**LIBRE, "prix_unitaire_ht": "400.00"}]
    )
    devis_ok = await _ok(await client.post(f"/devis/{devis['id']}/valider", headers=compte.auth))
    assert devis_ok["statut"] == "VALIDE"

    # Activation prélèvement SEPA -> ACTIF + facture abonnement générée.
    sepa = await _ok(
        await client.post(
            "/abonnement/simuler", json={"action": "ACTIVER_SEPA"}, headers=compte.auth
        )
    )
    assert sepa["statut"] == "ACTIF"
    assert sepa["moyen_paiement"] == "SEPA_DEBIT"
    assert len(sepa["factures"]) >= 1

    # Résiliation (ANNULE) -> bloque la validation d'un devis et l'émission d'une facture.
    annul = await _ok(
        await client.post("/abonnement/simuler", json={"action": "ANNULER"}, headers=compte.auth)
    )
    assert annul["statut"] == "ANNULE"

    brouillon_devis = await _devis(
        client, compte, client_id=cl["id"], lignes=[{**LIBRE, "prix_unitaire_ht": "200.00"}]
    )
    resp_val = await client.post(f"/devis/{brouillon_devis['id']}/valider", headers=compte.auth)
    assert resp_val.status_code == 409

    brouillon_fac = await _ok(
        await client.post(
            "/factures",
            json={
                "client_id": cl["id"],
                "type_facture": "FINALE",
                "lignes": [
                    {
                        "designation": "Intervention",
                        "type_ligne": "FORFAIT",
                        "unite": "FORFAIT",
                        "quantite": "1",
                        "prix_unitaire_ht": "200.00",
                    }
                ],
            },
            headers=compte.auth,
        ),
        201,
    )
    resp_em = await client.post(f"/factures/{brouillon_fac['id']}/emettre", headers=compte.auth)
    assert resp_em.status_code == 409


async def test_webhook_stripe_hmac_et_idempotence(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérification HMAC Stripe-Signature, mise à jour tenant et idempotence par event_id."""
    secret = "whsec_test_rudder_v2_secret"
    monkeypatch.setattr(get_settings(), "STRIPE_WEBHOOK_SECRET", SecretStr(secret))

    compte = await _compte_pret(client, outbox, registre)
    eid = str(compte.entreprise_id)
    evt_id = f"evt_test_{uuid4().hex[:12]}"
    inv_id = f"in_test_{uuid4().hex[:10]}"

    num_facture = f"STR-{uuid4().hex[:6]}"
    evenement = {
        "id": evt_id,
        "type": "invoice.paid",
        "data": {
            "object": {
                "id": inv_id,
                "number": num_facture,
                "customer": f"cus_{uuid4().hex[:8]}",
                "subscription": f"sub_{uuid4().hex[:8]}",
                "amount_paid": 2399,
                "invoice_pdf": "https://pay.stripe.com/invoice/test.pdf",
                "metadata": {"entreprise_id": eid},
            }
        },
    }
    corps = json.dumps(evenement).encode("utf-8")

    # Signature invalide -> 400.
    invalide = await client.post(
        "/webhooks/stripe",
        content=corps,
        headers={"Stripe-Signature": "t=123,v1=deadbeef", "Content-Type": "application/json"},
    )
    assert invalide.status_code == 400

    # Signature valide -> 200, traite=True et facture enregistrée sur l'entreprise.
    sig = _signer_stripe(corps, secret)
    ok = await _ok(
        await client.post(
            "/webhooks/stripe",
            content=corps,
            headers={"Stripe-Signature": sig, "Content-Type": "application/json"},
        )
    )
    assert ok == {"recu": True, "traite": True}

    abo = await _ok(await client.get("/abonnement", headers=compte.auth))
    assert abo["statut"] == "ACTIF"
    assert any(f["numero"] == num_facture for f in abo["factures"])

    # Rejeu du même event_id -> idempotent (traite=False, pas de doublon de facture).
    rejeu = await _ok(
        await client.post(
            "/webhooks/stripe",
            content=corps,
            headers={"Stripe-Signature": sig, "Content-Type": "application/json"},
        )
    )
    assert rejeu == {"recu": True, "traite": False}
    abo_rejeu = await _ok(await client.get("/abonnement", headers=compte.auth))
    assert len(abo_rejeu["factures"]) == len(abo["factures"])
