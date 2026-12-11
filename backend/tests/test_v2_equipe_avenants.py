"""Tests V2 : multi-utilisateurs (US-03), avenants (US-22) et dossier client complet (US-36)."""

from decimal import Decimal
from uuid import uuid4

from httpx import AsyncClient

from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import NOUVEAU_MOT_DE_PASSE, _login
from tests.test_m5_devis import LIBRE, _client, _compte_pret, _devis, _liste, _ok


async def test_equipe_invitation_role_revocation_et_rls(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-03 : invitation 72 h, acceptation, changement de rôle, révocation et cloisonnement RLS."""
    proprio_a = await _compte_pret(client, outbox, registre)
    proprio_b = await _compte_pret(client, outbox, registre)

    # Le propriétaire A voit au départ 1 membre (lui-même).
    equipe = await _liste(await client.get("/equipe", headers=proprio_a.auth))
    assert len(equipe) == 1
    assert equipe[0]["role"] == "PROPRIETAIRE"

    # Invitation d'un collaborateur.
    email_collab = f"collab-{uuid4().hex[:8]}@rudder-tests.example.com"
    registre.emails.append(email_collab)
    invite = await _ok(
        await client.post(
            "/equipe/inviter",
            json={
                "email": email_collab,
                "prenom": "Luc",
                "nom": "Durand",
                "role": "COLLABORATEUR",
            },
            headers=proprio_a.auth,
        ),
        201,
    )
    assert invite["role"] == "COLLABORATEUR"
    assert invite["email_verifie"] is False
    collab_id = invite["id"]

    # Récupération du jeton d'invitation depuis l'outbox et acceptation publique.
    jeton = outbox.dernier_jeton(email_collab)
    await _ok(
        await client.post(
            "/auth/accepter-invitation",
            json={
                "token": jeton,
                "nouveau_mot_de_passe": NOUVEAU_MOT_DE_PASSE,
                "cgu_acceptees": True,
                "politique_acceptee": True,
            },
        )
    )

    # Le collaborateur peut se connecter et accéder aux données de A (mais pas gérer l'équipe).
    resp_login = await _login(client, email_collab, NOUVEAU_MOT_DE_PASSE)
    assert resp_login.status_code == 200, resp_login.text
    tok_collab = resp_login.json()["access_token"]
    headers_collab = {"Authorization": f"Bearer {tok_collab}"}

    # Un client créé par A est visible par le collaborateur de A, pas par B.
    c_a = await _client(client, proprio_a, nom_ou_raison_sociale="Client Partagé A")
    clients_collab = await _liste(await client.get("/clients", headers=headers_collab))
    assert any(c["id"] == c_a["id"] for c in clients_collab)

    clients_b = await _liste(await client.get("/clients", headers=proprio_b.auth))
    assert not any(c["id"] == c_a["id"] for c in clients_b)

    # Le collaborateur ne peut pas inviter ni modifier l'équipe (403).
    assert (
        await client.post(
            "/equipe/inviter",
            json={"email": "autre@rudder-tests.example.com", "role": "COLLABORATEUR"},
            headers=headers_collab,
        )
    ).status_code == 403

    # Passage du collaborateur en PROPRIETAIRE par A, puis révocation.
    maj = await _ok(
        await client.patch(
            f"/equipe/{collab_id}/role",
            json={"role": "PROPRIETAIRE"},
            headers=proprio_a.auth,
        )
    )
    assert maj["role"] == "PROPRIETAIRE"

    # B ne peut pas modifier un membre de A (404 grâce à FORCE RLS).
    assert (
        await client.patch(
            f"/equipe/{collab_id}/role",
            json={"role": "COLLABORATEUR"},
            headers=proprio_b.auth,
        )
    ).status_code == 404

    resp_revok = await client.delete(f"/equipe/{collab_id}", headers=proprio_a.auth)
    assert resp_revok.status_code == 204
    assert len(await _liste(await client.get("/equipe", headers=proprio_a.auth))) == 1


async def test_avenants_et_dossier_client_complet(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-22 & US-36 : création d'avenants rattachés, PDF AVENANT et dossier client complet."""
    compte = await _compte_pret(client, outbox, registre)
    autre = await _compte_pret(client, outbox, registre)

    cl = await _client(
        client, compte, nom_ou_raison_sociale="Dupont Dossier", email="dupont@test.fr"
    )
    cid = cl["id"]

    # Devis standard validé puis accepté.
    devis = await _devis(
        client,
        compte,
        client_id=cid,
        objet="Cuisine complète",
        lignes=[{**LIBRE, "prix_unitaire_ht": "1000.00"}],
    )
    devis = await _ok(await client.post(f"/devis/{devis['id']}/valider", headers=compte.auth))
    assert devis["type_devis"] == "STANDARD"
    num_principal = devis["numero"]
    assert num_principal.startswith("D-")

    await _ok(
        await client.post(
            f"/devis/{devis['id']}/envoyer",
            json={"canal": "LIEN_PARTAGE"},
            headers=compte.auth,
        )
    )
    devis = await _ok(await client.post(f"/devis/{devis['id']}/accepter", headers=compte.auth))

    # Création d'un avenant depuis le devis accepté (US-22).
    avenant = await _ok(
        await client.post(
            f"/devis/{devis['id']}/avenant",
            json={"objet": "Ajout îlot central"},
            headers=compte.auth,
        ),
        201,
    )
    assert avenant["type_devis"] == "AVENANT"
    assert avenant["devis_principal_id"] == devis["id"]
    assert avenant["numero_devis_principal"] == num_principal
    assert avenant["statut"] == "BROUILLON"

    # Le devis principal liste son avenant.
    principal_lu = await _ok(await client.get(f"/devis/{devis['id']}", headers=compte.auth))
    assert len(principal_lu["avenants"]) == 1
    assert principal_lu["avenants"][0]["id"] == avenant["id"]

    # Ajout d'une ligne et validation de l'avenant : numérotation continue RG_04 + mention PDF.
    avenant = await _ok(
        await client.post(
            f"/devis/{avenant['id']}/lignes",
            json={**LIBRE, "designation": "Pose îlot", "prix_unitaire_ht": "500.00"},
            headers=compte.auth,
        ),
        201,
    )
    avenant = await _ok(await client.post(f"/devis/{avenant['id']}/valider", headers=compte.auth))
    assert avenant["numero"].startswith("D-")
    assert avenant["numero"] != num_principal

    apercu = await client.get(f"/devis/{avenant['id']}/apercu", headers=compte.auth)
    assert apercu.status_code == 200
    assert "AVENANT" in apercu.text

    # Création + émission d'une facture pour alimenter le dossier client (US-36).
    fac = await _ok(
        await client.post(
            f"/factures/depuis-devis/{devis['id']}",
            json={"type_facture": "ACOMPTE", "pourcentage_acompte": "30"},
            headers=compte.auth,
        ),
        201,
    )
    fac = await _ok(await client.post(f"/factures/{fac['id']}/emettre", headers=compte.auth))
    await _ok(
        await client.post(
            f"/factures/{fac['id']}/reglements",
            json={"montant_ttc": "360.00", "mode_reglement": "VIREMENT"},
            headers=compte.auth,
        ),
    )

    dossier = await _ok(await client.get(f"/clients/{cid}/dossier-complet", headers=compte.auth))
    kpi = dossier["indicateurs"]
    assert Decimal(kpi["total_devis_acceptes_ttc"]) == Decimal("1200.00")
    assert Decimal(kpi["total_facture_ttc"]) == Decimal("360.00")
    assert Decimal(kpi["total_encaisse_ttc"]) == Decimal("360.00")
    assert Decimal(kpi["reste_a_encaisser_ttc"]) == Decimal("0.00")
    assert len(dossier["factures"]) == 1
    assert len(dossier["chronologie"]) >= 2

    # Isolation RLS sur dossier client.
    assert (
        await client.get(f"/clients/{cid}/dossier-complet", headers=autre.auth)
    ).status_code == 404
