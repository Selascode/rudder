"""Conditions propres à un devis (m5, DEC-045) : durée de validité, délai d'intervention,
conditions de paiement, pénalités de retard et mention déchets.

Une valeur du devis l'emporte sur celle du profil ; `null` y revient ; à la validation, les
valeurs sont figées dans le devis (RG_05) et recopiées par une nouvelle version ou une
duplication. Isolation entre deux entreprises (RG_06).
"""

from datetime import date, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from app.modules.m5_devis.schemas import CONDITION_MAX_CARACTERES
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import Compte, _profil_complet
from tests.test_m5_devis import LIBRE, _client, _compte_pret, _devis, _ok

DECHETS_PROFIL = "Déchets triés et évacués en déchetterie agréée"
PENALITES_PROFIL = "Taux BCE + 10 points ; indemnité forfaitaire de 40 €"
CONDITIONS_PROFIL = str(_profil_complet()["conditions_paiement_defaut"])

PROPRES = {
    "duree_validite_jours": 45,
    "delai_intervention": "Début des travaux sous 3 semaines",
    "conditions_paiement": "Paiement à 15 jours",
    "penalites_retard": "Taux d'intérêt légal majoré de 5 points",
    "mention_dechets": "Gravats repris par l'entreprise",
}
CHAMPS = tuple(PROPRES)


@pytest.fixture
async def compte(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_pret(
        client,
        outbox,
        registre,
        mention_dechets_defaut=DECHETS_PROFIL,
        penalites_retard_defaut=PENALITES_PROFIL,
    )


async def _brouillon(client: AsyncClient, compte: Compte, **corps: object) -> dict[str, Any]:
    c = await _client(client, compte)
    return await _devis(
        client,
        compte,
        client_id=c["id"],
        lignes=[{**LIBRE, "prix_unitaire_ht": "100.00"}],
        **corps,
    )


def _conditions(d: dict[str, Any]) -> dict[str, Any]:
    return {cle: d[cle] for cle in CHAMPS}


async def test_nouveau_devis_sans_condition_propre(client: AsyncClient, compte: Compte) -> None:
    d = await _brouillon(client, compte)
    assert _conditions(d) == {
        "duree_validite_jours": 30,
        "delai_intervention": None,
        "conditions_paiement": None,
        "penalites_retard": None,
        "mention_dechets": None,
    }


async def test_conditions_propres_puis_retour_au_profil(
    client: AsyncClient, compte: Compte
) -> None:
    d = await _brouillon(client, compte)
    url = f"/devis/{d['id']}"
    d = await _ok(await client.patch(url, json=PROPRES, headers=compte.auth))
    assert _conditions(d) == PROPRES
    # Texte nettoyé de ses espaces, comme toute saisie.
    d = await _ok(
        await client.patch(url, json={"delai_intervention": "  Sous 8 jours "}, headers=compte.auth)
    )
    assert d["delai_intervention"] == "Sous 8 jours"

    # `null` : reprendre la valeur du profil ; les autres conditions ne bougent pas.
    d = await _ok(
        await client.patch(
            url, json={"mention_dechets": None, "conditions_paiement": None}, headers=compte.auth
        )
    )
    assert (d["mention_dechets"], d["conditions_paiement"]) == (None, None)
    assert d["penalites_retard"] == PROPRES["penalites_retard"]
    assert d["duree_validite_jours"] == 45


async def test_validation_fige_les_conditions_du_devis_sinon_celles_du_profil(
    client: AsyncClient, compte: Compte
) -> None:
    d = await _brouillon(client, compte)
    url = f"/devis/{d['id']}"
    propres = {k: v for k, v in PROPRES.items() if k != "mention_dechets"}
    await _ok(await client.patch(url, json=propres, headers=compte.auth))

    v = await _ok(await client.post(f"{url}/valider", headers=compte.auth))
    assert _conditions(v) == {**propres, "mention_dechets": DECHETS_PROFIL}
    emission = date.fromisoformat(v["date_emission"])
    assert date.fromisoformat(v["date_validite"]) == emission + timedelta(days=45)
    snapshot = v["snapshot_legal"]
    assert snapshot["conditions_paiement"] == PROPRES["conditions_paiement"]
    assert snapshot["penalites_retard"] == PROPRES["penalites_retard"]
    assert snapshot["mention_dechets"] == DECHETS_PROFIL

    # RG_05 : plus aucune condition ne change, même en revenant au profil.
    for corps in (
        {"conditions_paiement": "Autre"},
        {"mention_dechets": None},
        {"duree_validite_jours": 10},
    ):
        resp = await client.patch(url, json=corps, headers=compte.auth)
        assert resp.status_code == 409, resp.text

    # Le profil change ensuite : le devis validé garde ses conditions.
    await _ok(
        await client.patch(
            "/entreprise",
            json={
                "conditions_paiement_defaut": "Paiement à réception",
                "mention_dechets_defaut": "Autre",
            },
            headers=compte.auth,
        )
    )
    assert _conditions(await _ok(await client.get(url, headers=compte.auth))) == _conditions(v)


async def test_brouillon_sans_condition_propre_suit_le_profil_jusqu_a_la_validation(
    client: AsyncClient, compte: Compte
) -> None:
    d = await _brouillon(client, compte)
    await _ok(
        await client.patch(
            "/entreprise",
            json={"conditions_paiement_defaut": "Paiement à 60 jours"},
            headers=compte.auth,
        )
    )
    v = await _ok(await client.post(f"/devis/{d['id']}/valider", headers=compte.auth))
    assert v["conditions_paiement"] == "Paiement à 60 jours"
    assert (v["penalites_retard"], v["mention_dechets"]) == (PENALITES_PROFIL, DECHETS_PROFIL)
    assert v["duree_validite_jours"] == 30 and v["delai_intervention"] is None


async def test_nouvelle_version_et_duplication_reprennent_les_conditions(
    client: AsyncClient, compte: Compte
) -> None:
    d = await _brouillon(client, compte)
    url = f"/devis/{d['id']}"
    await _ok(
        await client.patch(url, json={**PROPRES, "mention_dechets": None}, headers=compte.auth)
    )
    v1 = await _ok(await client.post(f"{url}/valider", headers=compte.auth))

    v2 = await _ok(await client.post(f"{url}/nouvelle-version", headers=compte.auth), 201)
    copie = await _ok(await client.post(f"{url}/dupliquer", json={}, headers=compte.auth), 201)
    for nouveau in (v2, copie):
        # Valeurs figées de la version validée, devenues propres au nouveau devis (MPD).
        assert _conditions(nouveau) == _conditions(v1)
        assert nouveau["statut"] == "BROUILLON"
    # Le nouveau brouillon reste modifiable et peut revenir au profil.
    v2 = await _ok(
        await client.patch(
            f"/devis/{v2['id']}", json={"mention_dechets": None}, headers=compte.auth
        )
    )
    assert v2["mention_dechets"] is None


@pytest.mark.parametrize(
    "corps",
    [
        {"delai_intervention": "x" * (CONDITION_MAX_CARACTERES + 1)},
        {"conditions_paiement": "x" * (CONDITION_MAX_CARACTERES + 1)},
        {"penalites_retard": "x" * (CONDITION_MAX_CARACTERES + 1)},
        {"mention_dechets": "x" * (CONDITION_MAX_CARACTERES + 1)},
        {"delai_intervention": "   "},
        {"conditions_paiement": ""},
        {"duree_validite_jours": 0},
        {"duree_validite_jours": 366},
        {"duree_validite_jours": None},
    ],
    ids=lambda c: f"{next(iter(c))}={str(next(iter(c.values())))[:6]!r}",
)
async def test_conditions_invalides_refusees(
    client: AsyncClient, compte: Compte, corps: dict[str, object]
) -> None:
    d = await _brouillon(client, compte)
    resp = await client.patch(f"/devis/{d['id']}", json=corps, headers=compte.auth)
    assert resp.status_code == 422, resp.text
    assert _conditions(
        await _ok(await client.get(f"/devis/{d['id']}", headers=compte.auth))
    ) == _conditions(d)


async def test_bornes_acceptees(client: AsyncClient, compte: Compte) -> None:
    # Borne écrite en dur : contrat partagé avec le frontend (`CONDITION_MAX` de m5/devis.ts).
    assert CONDITION_MAX_CARACTERES == 1000
    d = await _brouillon(client, compte)
    corps = {"duree_validite_jours": 365, "delai_intervention": "x" * 1000}
    d = await _ok(await client.patch(f"/devis/{d['id']}", json=corps, headers=compte.auth))
    assert d["duree_validite_jours"] == 365 and len(d["delai_intervention"]) == 1000
    d = await _ok(
        await client.patch(
            f"/devis/{d['id']}", json={"duree_validite_jours": 1}, headers=compte.auth
        )
    )
    assert d["duree_validite_jours"] == 1


async def test_isolation_des_conditions_entre_deux_entreprises(
    client: AsyncClient, compte: Compte, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    autre = await _compte_pret(client, outbox, registre)
    d = await _brouillon(client, compte)
    await _ok(await client.patch(f"/devis/{d['id']}", json=PROPRES, headers=compte.auth))

    resp = await client.patch(
        f"/devis/{d['id']}", json={"conditions_paiement": "Volé"}, headers=autre.auth
    )
    assert resp.status_code == 404
    assert (await client.get(f"/devis/{d['id']}", headers=autre.auth)).status_code == 404
    relu = await _ok(await client.get(f"/devis/{d['id']}", headers=compte.auth))
    assert _conditions(relu) == PROPRES
