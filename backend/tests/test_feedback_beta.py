"""Retours bêta dans l'app (`POST /feedback`, `GET /feedback`)
et lecture back-office (`GET /admin/feedbacks`)."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.modules.m7_backoffice import membres
from app.modules.m7_backoffice.app import app as app_backoffice
from tests.conftest import OutboxEmailSender, RegistreComptes, ip_aleatoire, owner_transaction
from tests.test_m1_auth import _compte_verifie
from tests.test_m7_backoffice import MOT_DE_PASSE_EQUIPE, _connexion, _supprimer_membres


@pytest.fixture
async def _totp_actif(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "BACKOFFICE_TOTP_REQUIS", True)


@pytest.fixture
async def client_bo() -> AsyncIterator[tuple[AsyncClient, UUID, dict[str, str]]]:
    email = f"equipe-fb-{uuid4().hex[:8]}@rudder-tests.example.com"
    secret = await membres.creer(email, "Équipe Feedback", MOT_DE_PASSE_EQUIPE)
    async with owner_transaction() as s:
        mid = (
            await s.execute(text("SELECT id FROM membre_equipe WHERE email = :e"), {"e": email})
        ).scalar_one()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app_backoffice, client=(ip_aleatoire(), 4242)),
            base_url="http://backoffice.test",
        ) as bo:
            resp = await _connexion(bo, email, secret)
            assert resp.status_code == 200, resp.text
            auth = {"Authorization": f"Bearer {resp.json()['access_token']}"}
            yield bo, mid, auth
    finally:
        await _supprimer_membres(mid)


async def test_creation_et_isolation_feedback_beta(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)

    r = await client.post(
        "/feedback",
        json={
            "categorie": "UX",
            "note": 5,
            "page": "/devis/nouveau",
            "plateforme": "ios",
            "viewport": "390x844",
            "message": "Super fluide à dicter sur le chantier.",
        },
        headers=a.auth,
    )
    assert r.status_code == 201, r.text
    cree = r.json()
    assert cree["categorie"] == "UX"
    assert cree["note"] == 5
    assert cree["plateforme"] == "ios"

    liste_a = (await client.get("/feedback", headers=a.auth)).json()
    liste_b = (await client.get("/feedback", headers=b.auth)).json()
    assert [x["id"] for x in liste_a] == [cree["id"]]
    assert liste_b == []


@pytest.mark.parametrize(
    "corps",
    [
        {"categorie": "INCONNUE", "page": "/accueil", "message": "Test invalide"},
        {"categorie": "BUG", "page": "/accueil", "message": "ab"},
        {"categorie": "BUG", "note": 6, "page": "/accueil", "message": "Note trop haute"},
        {"categorie": "BUG", "page": "/accueil", "plateforme": "windows", "message": "Plateforme"},
    ],
)
async def test_feedback_refuse_entrees_invalides(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    corps: dict[str, object],
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    r = await client.post("/feedback", json=corps, headers=a.auth)
    assert r.status_code == 422, r.text


@pytest.mark.usefixtures("_totp_actif")
async def test_backoffice_lit_feedbacks_beta(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    client_bo: tuple[AsyncClient, UUID, dict[str, str]],
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    await client.patch(
        "/entreprise", json={"nom_commercial": "Atelier Test Feedback"}, headers=a.auth
    )
    cree = await client.post(
        "/feedback",
        json={
            "categorie": "BUG",
            "note": 3,
            "page": "/factures",
            "plateforme": "android",
            "viewport": "412x915",
            "message": "Bouton un peu bas sur petit écran.",
        },
        headers=a.auth,
    )
    assert cree.status_code == 201, cree.text
    fb_id = cree.json()["id"]

    bo, _, auth_bo = client_bo
    tous = await bo.get("/admin/feedbacks", headers=auth_bo)
    assert tous.status_code == 200, tous.text
    trouve = [f for f in tous.json() if f["id"] == fb_id]
    assert len(trouve) == 1
    assert trouve[0]["entreprise_nom"] == "Atelier Test Feedback"
    assert trouve[0]["plateforme"] == "android"

    filtres_ux = await bo.get("/admin/feedbacks?categorie=UX", headers=auth_bo)
    assert filtres_ux.status_code == 200
    assert all(f["id"] != fb_id for f in filtres_ux.json())
