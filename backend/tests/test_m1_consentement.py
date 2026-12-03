"""Retrait du consentement à la dictée (RGPD art. 7.3, prérequis de M2).

Le retrait pose `revoque_le` sans rien effacer (historique conservé), ne touche ni aux CGU
ni à la politique de confidentialité, et n'agit que sur l'utilisateur connecté (RG_06).
"""

from typing import Any

from httpx import AsyncClient
from sqlalchemy import text

from app.core.database import tenant_transaction
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import Compte, _compte_verifie

RETRAIT = "/consentements/TRAITEMENT_VOCAL_IA/retrait"
DICTEE = {"type_consentement": "TRAITEMENT_VOCAL_IA", "version_document": "2026-11"}


async def _consentir(client: AsyncClient, compte: Compte) -> dict[str, Any]:
    resp = await client.post("/consentements", json=DICTEE, headers=compte.auth)
    assert resp.status_code == 201, resp.text
    corps: dict[str, Any] = resp.json()
    return corps


def _actifs(liste: list[dict[str, Any]]) -> set[str]:
    return {c["type_consentement"] for c in liste if c["revoque_le"] is None}


async def test_retrait_puis_nouveau_consentement(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    donne = await _consentir(client, compte)

    resp = await client.post(RETRAIT, headers=compte.auth)
    assert resp.status_code == 200, resp.text
    liste = resp.json()
    assert _actifs(liste) == {"CGU", "POLITIQUE_CONFIDENTIALITE"}  # le reste du compte intact
    retire = next(c for c in liste if c["id"] == donne["id"])
    assert retire["revoque_le"] is not None and retire["accepte_le"] == donne["accepte_le"]
    assert (await client.get("/consentements", headers=compte.auth)).json() == liste

    # Rien à retirer une seconde fois.
    deuxieme = await client.post(RETRAIT, headers=compte.auth)
    assert deuxieme.status_code == 409
    assert "rien à retirer" in deuxieme.json()["detail"]

    # Nouveau consentement possible ; l'historique garde le retrait.
    await _consentir(client, compte)
    liste = (await client.get("/consentements", headers=compte.auth)).json()
    dictees = [c for c in liste if c["type_consentement"] == "TRAITEMENT_VOCAL_IA"]
    assert len(dictees) == 2 and sum(c["revoque_le"] is None for c in dictees) == 1
    assert (await client.post(RETRAIT, headers=compte.auth)).status_code == 200


async def test_cgu_et_politique_ne_se_retirent_pas_ici(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    for type_consentement in ("CGU", "POLITIQUE_CONFIDENTIALITE"):
        resp = await client.post(f"/consentements/{type_consentement}/retrait", headers=compte.auth)
        assert resp.status_code in (404, 405), type_consentement
    liste = (await client.get("/consentements", headers=compte.auth)).json()
    assert _actifs(liste) == {"CGU", "POLITIQUE_CONFIDENTIALITE"}
    assert (await client.post(RETRAIT, headers=compte.auth)).status_code == 409


async def test_retrait_sans_jeton_401(client: AsyncClient) -> None:
    assert (await client.post(RETRAIT)).status_code == 401


async def test_retrait_isole_entre_deux_entreprises(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)
    await _consentir(client, a)
    dictee_b = await _consentir(client, b)

    assert (await client.post(RETRAIT, headers=a.auth)).status_code == 200
    liste_b = (await client.get("/consentements", headers=b.auth)).json()
    assert "TRAITEMENT_VOCAL_IA" in _actifs(liste_b)

    # En base, sous le contexte de A : le consentement de B reste hors d'atteinte (RLS).
    async with tenant_transaction(a.entreprise_id, a.utilisateur_id) as s:
        touche = await s.execute(
            text(
                "UPDATE consentement_utilisateur SET revoque_le = now() "
                "WHERE id = :id AND revoque_le IS NULL RETURNING id"
            ),
            {"id": dictee_b["id"]},
        )
        assert touche.all() == []
    liste_b = (await client.get("/consentements", headers=b.auth)).json()
    assert "TRAITEMENT_VOCAL_IA" in _actifs(liste_b)
