"""Notifications de traitement (US-11) et signalements d'erreur IA (US-12)."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.mail import OutgoingEmail
from app.modules.m2_ia import worker
from app.modules.m2_ia.fournisseurs import (
    PHRASE_PANNE_SIMULEE,
    Fournisseurs,
    SimulateurExtraction,
    SimulateurTranscription,
)
from tests.conftest import OutboxEmailSender, RegistreComptes, ip_aleatoire
from tests.test_m1_auth import Compte
from tests.test_m2_ia import _compte_ia, _ecrit


class _SmtpEnPanne:
    async def send(self, email: OutgoingEmail) -> None:
        raise OSError("Relais SMTP hors ligne")


@pytest.fixture
async def compte(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_ia(client, outbox, registre)


@pytest.fixture
async def compte_b(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_ia(client, outbox, registre)


def _h(compte: Compte) -> dict[str, str]:
    return {"Authorization": f"Bearer {compte.access_token}"}


def _simulateur() -> Fournisseurs:
    return Fournisseurs(SimulateurTranscription(), SimulateurExtraction())


async def _creer_et_traiter(
    client: AsyncClient,
    compte: Compte,
    texte: str,
    *,
    sender: Any = None,
) -> dict[str, Any]:
    r = await _ecrit(client, compte, texte=texte)
    assert r.status_code == 202
    demande_id = r.json()["id"]
    await worker.traiter_une_demande(
        _simulateur(), entreprise_id=compte.entreprise_id, sender=sender
    )
    detail = await client.get(f"/demandes/{demande_id}", headers=_h(compte))
    assert detail.status_code == 200
    return dict(detail.json())


# ---------------------------------------------------------------------------
# US-11 : préférences, e-mail neutre du worker et accusé du bandeau
# ---------------------------------------------------------------------------


async def test_preferences_notifications_par_defaut_et_bascule(
    client: AsyncClient, compte: Compte
) -> None:
    me = await client.get("/me", headers=_h(compte))
    assert me.status_code == 200
    assert me.json()["utilisateur"]["notifications_email_actives"] is True

    desactive = await client.patch(
        "/me/preferences",
        headers=_h(compte),
        json={"notifications_email_actives": False},
    )
    assert desactive.status_code == 200
    assert desactive.json()["notifications_email_actives"] is False

    # Champ inconnu refusé (extra="forbid").
    invalide = await client.patch(
        "/me/preferences",
        headers=_h(compte),
        json={"notifications_email_actives": True, "role": "COLLABORATEUR"},
    )
    assert invalide.status_code == 422

    reactive = await client.patch(
        "/me/preferences",
        headers=_h(compte),
        json={"notifications_email_actives": True},
    )
    assert reactive.status_code == 200
    assert reactive.json()["notifications_email_actives"] is True


async def test_worker_envoie_email_neutre_quand_pret_et_respecte_interrupteur(
    client: AsyncClient, compte: Compte, outbox: OutboxEmailSender
) -> None:
    outbox.sent.clear()
    secret = "CONFIDENTIEL-SDB-DUPONT"
    detail = await _creer_et_traiter(
        client, compte, f"Pose de 12 m² de carrelage chez {secret}", sender=outbox
    )
    assert detail["statut"] == "PRET"
    assert detail["devis_id"] is not None
    assert len(outbox.sent) == 1
    mail = outbox.sent[0]
    assert mail.to == compte.email
    assert "prêt" in mail.subject.lower()
    assert f"/devis/{detail['devis_id']}/revision/1" in mail.text
    # Aucune donnée métier ni transcription dans l'e-mail (minimisation RGPD).
    assert secret not in mail.text and secret not in mail.html
    assert "carrelage" not in mail.text.lower() and "carrelage" not in mail.html.lower()

    # Interrupteur désactivé : aucun e-mail envoyé.
    outbox.sent.clear()
    await client.patch(
        "/me/preferences",
        headers=_h(compte),
        json={"notifications_email_actives": False},
    )
    detail2 = await _creer_et_traiter(
        client, compte, "Pose de 3 prises électriques dans le salon", sender=outbox
    )
    assert detail2["statut"] == "PRET"
    assert outbox.sent == []


async def test_worker_envoie_email_sur_erreur_et_resiste_a_une_panne_smtp(
    client: AsyncClient, compte: Compte, outbox: OutboxEmailSender
) -> None:
    outbox.sent.clear()
    detail = await _creer_et_traiter(client, compte, PHRASE_PANNE_SIMULEE, sender=outbox)
    assert detail["statut"] == "ERREUR"
    assert len(outbox.sent) == 1
    assert outbox.sent[0].to == compte.email
    assert f"/devis/dictees/{detail['id']}" in outbox.sent[0].text
    assert PHRASE_PANNE_SIMULEE not in outbox.sent[0].text

    # Une panne SMTP ne fait jamais échouer le traitement d'une dictée.
    detail_ok = await _creer_et_traiter(
        client, compte, "Pose de 5 m² de parquet flottant", sender=_SmtpEnPanne()
    )
    assert detail_ok["statut"] == "PRET"
    assert detail_ok["devis_id"] is not None


async def test_bandeau_notification_vue_reinitialisee_au_reessai_et_rls(
    client: AsyncClient, compte: Compte, compte_b: Compte
) -> None:
    detail = await _creer_et_traiter(client, compte, PHRASE_PANNE_SIMULEE)
    did = detail["id"]
    assert detail["notification_vue_le"] is None

    # Entreprise B ne peut pas marquer vue la demande de A (RLS).
    refus = await client.post(f"/demandes/{did}/notification-vue", headers=_h(compte_b))
    assert refus.status_code == 404

    vue = await client.post(f"/demandes/{did}/notification-vue", headers=_h(compte))
    assert vue.status_code == 200
    horodatage = vue.json()["notification_vue_le"]
    assert horodatage is not None

    # Idempotent : l'horodatage initial est conservé.
    vue2 = await client.post(f"/demandes/{did}/notification-vue", headers=_h(compte))
    assert vue2.status_code == 200
    assert vue2.json()["notification_vue_le"] == horodatage

    # « Réessayer » remet notification_vue_le à NULL pour la prochaine notification.
    relance = await client.post(f"/demandes/{did}/reessayer", headers=_h(compte))
    assert relance.status_code == 200
    assert relance.json()["notification_vue_le"] is None


# ---------------------------------------------------------------------------
# US-12 : signalements d'erreur IA (artisan + lecture back-office)
# ---------------------------------------------------------------------------


async def test_signalement_ia_cycle_complet_limites_et_rls(
    client: AsyncClient, compte: Compte, compte_b: Compte
) -> None:
    # Avant traitement (ENVOYE) : 409.
    en_attente = await _ecrit(client, compte, texte="Pose de 2 portes intérieures")
    assert en_attente.status_code == 202
    refus_statut = await client.post(
        f"/demandes/{en_attente.json()['id']}/signalements",
        headers=_h(compte),
        json={"objet": "LIGNES", "commentaire": "Trop tôt"},
    )
    assert refus_statut.status_code == 409

    # Après traitement (PRET) : création OK.
    await worker.traiter_une_demande(_simulateur(), entreprise_id=compte.entreprise_id)
    did = en_attente.json()["id"]

    # Objet invalide ou commentaire vide / trop long : 422.
    assert (
        await client.post(
            f"/demandes/{did}/signalements",
            headers=_h(compte),
            json={"objet": "INCONNU"},
        )
    ).status_code == 422
    assert (
        await client.post(
            f"/demandes/{did}/signalements",
            headers=_h(compte),
            json={"objet": "TRANSCRIPTION", "commentaire": "   "},
        )
    ).status_code == 422

    # Entreprise B : 404 (RLS).
    assert (
        await client.post(
            f"/demandes/{did}/signalements",
            headers=_h(compte_b),
            json={"objet": "LIGNES"},
        )
    ).status_code == 404

    cree = await client.post(
        f"/demandes/{did}/signalements",
        headers=_h(compte),
        json={"objet": "QUANTITE", "commentaire": "14 m² compris comme 4 m²"},
    )
    assert cree.status_code == 201
    corps = cree.json()
    assert corps["objet"] == "QUANTITE"
    assert corps["commentaire"] == "14 m² compris comme 4 m²"

    # Le détail de la demande expose le signalement.
    detail = await client.get(f"/demandes/{did}", headers=_h(compte))
    assert detail.status_code == 200
    assert len(detail.json()["signalements"]) == 1
    assert detail.json()["signalements"][0]["id"] == corps["id"]

    # Plafond de 5 signalements par demande.
    for _ in range(4):
        assert (
            await client.post(
                f"/demandes/{did}/signalements",
                headers=_h(compte),
                json={"objet": "AUTRE"},
            )
        ).status_code == 201
    assert (
        await client.post(
            f"/demandes/{did}/signalements",
            headers=_h(compte),
            json={"objet": "AUTRE"},
        )
    ).status_code == 409


async def test_signalements_visibles_en_backoffice(
    client: AsyncClient,
    compte: Compte,
    compte_b: Compte,
    registre: RegistreComptes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from httpx import ASGITransport

    from app.core.config import get_settings
    from app.modules.m7_backoffice import app as bo_module
    from app.modules.m7_backoffice import membres, totp
    from tests.conftest import owner_transaction

    monkeypatch.setenv("BACKOFFICE_JWT_SECRET", "secret-backoffice-tests-us12-32-caracteres")
    get_settings.cache_clear()
    try:
        detail = await _creer_et_traiter(client, compte, "Pose de 4 volets roulants")
        did = detail["id"]
        await client.post(
            f"/demandes/{did}/signalements",
            headers=_h(compte),
            json={"objet": "CATALOGUE", "commentaire": "Prestation volets non rapprochée"},
        )

        # Création d'un membre d'équipe temporaire et connexion TOTP.
        from datetime import UTC, datetime

        email_bo = f"equipe-us12-{uuid.uuid4().hex[:8]}@rudder-tests.example.com"
        secret_bo = await membres.creer(email_bo, "Équipe Test", "MotDePasse!Equipe2026")
        try:
            async with AsyncClient(
                transport=ASGITransport(app=bo_module.app, client=(ip_aleatoire(), 4242)),
                base_url="http://backoffice",
            ) as bo:
                login = await bo.post(
                    "/admin/connexion",
                    json={
                        "email": email_bo,
                        "mot_de_passe": "MotDePasse!Equipe2026",
                        "code_totp": totp.code(secret_bo, totp.pas(datetime.now(UTC))),
                    },
                )
                assert login.status_code == 200
                bo_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

                r = await bo.get(
                    "/admin/signalements",
                    headers=bo_headers,
                    params={"entreprise_id": str(compte.entreprise_id)},
                )
                assert r.status_code == 200
                items = r.json()
                assert len(items) == 1
                assert items[0]["demande_source_id"] == did
                assert items[0]["objet"] == "CATALOGUE"
                assert items[0]["commentaire"] == "Prestation volets non rapprochée"

                # Aucun signalement pour l'entreprise B.
                r_b = await bo.get(
                    "/admin/signalements",
                    headers=bo_headers,
                    params={"entreprise_id": str(compte_b.entreprise_id)},
                )
                assert r_b.status_code == 200
                assert r_b.json() == []
        finally:
            async with owner_transaction() as s:
                from sqlalchemy import text

                await s.execute(
                    text("DELETE FROM membre_equipe WHERE lower(email) LIKE 'equipe-us12-%'")
                )
    finally:
        get_settings.cache_clear()
