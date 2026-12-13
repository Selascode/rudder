"""Tests V2 : relances devis (US-37) et signature électronique SES eIDAS avec OTP (US-38)."""

import base64
import io
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import yaml
from httpx import AsyncClient, Response
from PIL import Image, ImageDraw
from pypdf import PdfReader
from sqlalchemy import text

from app.core.sms import SimulateurSmsSender, get_sms_sender
from app.main import app
from app.modules.m8_jobs.relances import executer_passe_relances
from tests.conftest import OutboxEmailSender, RegistreComptes, owner_transaction
from tests.outils_migrations import alembic, dsn_asyncpg
from tests.test_m1_auth import Compte
from tests.test_m5_devis import LIBRE, _client, _compte_pret, _devis, _liste, _ok
from tests.test_socle_roles import COMPOSE_FILE


def _signature_png_data_url() -> str:
    img = Image.new("RGBA", (200, 80), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)
    draw.line([(10, 60), (80, 20), (160, 55)], fill=(23, 36, 58, 255), width=4)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


async def _devis_envoye_avec_lien(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> tuple[Compte, str, str, str]:
    compte = await _compte_pret(client, outbox, registre)
    cl = await _client(
        client,
        compte,
        nom_ou_raison_sociale="Martin Signature",
        email="martin@rudder-tests.example.com",
        telephone="+33611223344",
    )
    devis = await _devis(
        client,
        compte,
        client_id=cl["id"],
        objet="Peinture façade",
        lignes=[{**LIBRE, "prix_unitaire_ht": "1500.00"}],
    )
    devis = await _ok(await client.post(f"/devis/{devis['id']}/valider", headers=compte.auth))
    envoi = await _ok(
        await client.post(
            f"/devis/{devis['id']}/envoyer",
            json={"canal": "LIEN_PARTAGE"},
            headers=compte.auth,
        )
    )
    jeton = envoi["lien"].rstrip("/").split("/")[-1]
    return compte, devis["id"], jeton, cl["id"]


async def test_relances_entreprise_manuelle_et_job_auto(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-37 : paramétrage relances, relance manuelle, job auto et annulation post-réponse."""
    compte = await _compte_pret(client, outbox, registre)
    autre = await _compte_pret(client, outbox, registre)

    # Activation relances automatiques sur l'entreprise.
    cfg = await _ok(
        await client.patch(
            "/entreprise/relances",
            json={
                "relances_auto_actives": True,
                "relances_delais_jours": [2, 5],
                "relances_max": 2,
                "relances_message_defaut": "Pensez à consulter notre proposition.",
            },
            headers=compte.auth,
        )
    )
    assert cfg["relances_auto_actives"] is True
    assert cfg["relances_delais_jours"] == [2, 5]

    cl = await _client(client, compte, email="client-relance@rudder-tests.example.com")
    devis = await _devis(
        client,
        compte,
        client_id=cl["id"],
        lignes=[{**LIBRE, "prix_unitaire_ht": "800.00"}],
    )
    devis = await _ok(await client.post(f"/devis/{devis['id']}/valider", headers=compte.auth))
    await _ok(
        await client.post(
            f"/devis/{devis['id']}/envoyer",
            json={"canal": "EMAIL", "destinataire": "client-relance@rudder-tests.example.com"},
            headers=compte.auth,
        )
    )

    # Vieillit la date d'envoi de 3 jours pour rendre la 1ère relance (délai 2j) exigible.
    async with owner_transaction() as s:
        await s.execute(text("SET LOCAL session_replication_role = replica"))
        await s.execute(
            text("UPDATE devis SET envoye_le = :passee WHERE id = :did"),
            {"passee": datetime.now(UTC) - timedelta(days=3), "did": devis["id"]},
        )

    nb = await executer_passe_relances(sender=outbox)
    assert nb >= 1

    # Relance manuelle + isolation RLS B.
    rel_man = await _ok(
        await client.post(
            f"/devis/{devis['id']}/relancer",
            json={"message": "Relance téléphonique suivie par mail."},
            headers=compte.auth,
        )
    )
    assert rel_man["declenchee_par"] == "MANUEL"
    assert rel_man["statut"] == "ENVOYEE"

    hist = await _liste(await client.get(f"/devis/{devis['id']}/relances", headers=compte.auth))
    assert any(r["declenchee_par"] == "AUTO" and r["statut"] == "ENVOYEE" for r in hist)
    assert any(r["declenchee_par"] == "MANUEL" and r["statut"] == "ENVOYEE" for r in hist)

    assert (
        await client.get(f"/devis/{devis['id']}/relances", headers=autre.auth)
    ).status_code == 404

    # Une fois accepté, plus aucune relance automatique ne part.
    await _ok(await client.post(f"/devis/{devis['id']}/accepter", headers=compte.auth))
    nb_apres = await executer_passe_relances(sender=outbox)
    assert nb_apres == 0


async def test_signature_electronique_ses_otp_email_sms_et_pdf_signe(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-38 : OTP SMS + eIDAS signature manuscrite PNG + certificat SHA-256 + PDF signé."""
    sms_sim = SimulateurSmsSender()
    app.dependency_overrides[get_sms_sender] = lambda: sms_sim
    try:
        compte, devis_id, jeton, _cid = await _devis_envoye_avec_lien(client, outbox, registre)
        auth = compte.auth

        info = await _ok(await client.get(f"/public/devis/{jeton}/info"))
        assert info["statut"] == "ENVOYE"
        assert info["client_email_masque"]
        assert info["client_telephone_masque"]

        # Demande OTP SMS : code simulé transmis via SimulateurSmsSender et renvoyé en dev.
        otp_resp = await _ok(
            await client.post(
                f"/public/devis/{jeton}/signature/otp",
                json={"canal": "SMS"},
            )
        )
        assert otp_resp["canal"] == "SMS"
        assert len(sms_sim.envoyes) == 1
        code = otp_resp["code_dev"]
        assert isinstance(code, str) and len(code) == 6

        # Un mauvais code OTP est refusé.
        mauvais = await client.post(
            f"/public/devis/{jeton}/signature/signer",
            json={
                "signataire_nom": "Jean Martin",
                "signature_png_data_url": _signature_png_data_url(),
                "bon_pour_accord": True,
                "code_otp": "000000",
            },
        )
        assert mauvais.status_code == 400

        # Validation avec le vrai code OTP -> devis ACCEPTE + certificat eIDAS + PDF signé.
        preuve = await _ok(
            await client.post(
                f"/public/devis/{jeton}/signature/signer",
                json={
                    "signataire_nom": "Jean Martin",
                    "signature_png_data_url": _signature_png_data_url(),
                    "bon_pour_accord": True,
                    "code_otp": code,
                },
            )
        )
        assert preuve["signataire_nom"] == "Jean Martin"
        assert preuve["canal_otp"] == "SMS"
        assert preuve["pdf_signe_disponible"] is True
        assert len(preuve["hash_pdf_original"]) == 64
        assert preuve["hash_pdf_signe"] and len(preuve["hash_pdf_signe"]) == 64

        # Consultation preuve & téléchargement PDF signé (public + authentifié).
        preuve_art = await _ok(await client.get(f"/devis/{devis_id}/signature", headers=auth))
        assert preuve_art["id"] == preuve["id"]

        pdf_pub = await client.get(f"/public/devis/{jeton}/pdf-signe")
        assert pdf_pub.status_code == 200
        assert pdf_pub.headers["content-type"] == "application/pdf"
        lecteur = PdfReader(io.BytesIO(pdf_pub.content))
        texte_pdf = "\n".join(p.extract_text() or "" for p in lecteur.pages)
        assert "CERTIFICAT DE SIGNATURE" in texte_pdf or "Jean Martin" in texte_pdf

        pdf_art = await client.get(f"/devis/{devis_id}/pdf-signe", headers=auth)
        assert pdf_art.status_code == 200
        assert pdf_art.content == pdf_pub.content
    finally:
        app.dependency_overrides.pop(get_sms_sender, None)


async def _signer(client: AsyncClient, jeton: str, code: str) -> Response:
    return await client.post(
        f"/public/devis/{jeton}/signature/signer",
        json={
            "signataire_nom": "Jean Martin",
            "signature_png_data_url": _signature_png_data_url(),
            "bon_pour_accord": True,
            "code_otp": code,
        },
    )


async def test_cinq_codes_faux_bloquent_le_bon_code(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """Chaque essai raté est enregistré : le bon code est refusé après cinq erreurs (DEC-071)."""
    sms_sim = SimulateurSmsSender()
    app.dependency_overrides[get_sms_sender] = lambda: sms_sim
    try:
        compte, devis_id, jeton, _ = await _devis_envoye_avec_lien(client, outbox, registre)
        url_otp = f"/public/devis/{jeton}/signature/otp"
        code = (await _ok(await client.post(url_otp, json={"canal": "SMS"})))["code_dev"]
        faux = "111111" if code != "111111" else "222222"
        for _essai in range(5):
            refus = await _signer(client, jeton, faux)
            assert refus.status_code == 400
            assert "incorrect" in refus.json()["detail"]

        bloque = await _signer(client, jeton, code)
        assert bloque.status_code == 400
        assert "Trop de tentatives" in bloque.json()["detail"]
        devis = await _ok(await client.get(f"/devis/{devis_id}", headers=compte.auth))
        assert devis["statut"] == "ENVOYE"

        # Un nouveau code rouvre la signature.
        code = (await _ok(await client.post(url_otp, json={"canal": "SMS"})))["code_dev"]
        assert (await _signer(client, jeton, code)).status_code == 200
    finally:
        app.dependency_overrides.pop(get_sms_sender, None)


async def test_cinq_codes_par_heure_au_plus(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    sms_sim = SimulateurSmsSender()
    app.dependency_overrides[get_sms_sender] = lambda: sms_sim
    try:
        _, devis_id, jeton, _ = await _devis_envoye_avec_lien(client, outbox, registre)
        url_otp = f"/public/devis/{jeton}/signature/otp"
        for _envoi in range(5):
            await _ok(await client.post(url_otp, json={"canal": "SMS"}))
        refus = await client.post(url_otp, json={"canal": "SMS"})
        assert refus.status_code == 429
        assert len(sms_sim.envoyes) == 5

        async with owner_transaction() as s:
            await s.execute(
                text(
                    "UPDATE signature_otp SET created_at = created_at - interval '61 minutes' "
                    "WHERE devis_id = :d"
                ),
                {"d": devis_id},
            )
        await _ok(await client.post(url_otp, json={"canal": "SMS"}))
    finally:
        app.dependency_overrides.pop(get_sms_sender, None)


async def _fonctions_otp(url_owner: str) -> dict[str, tuple[str, str]]:
    conn = await asyncpg.connect(dsn_asyncpg(url_owner))
    try:
        lignes = await conn.fetch(
            "SELECT proname, pg_get_functiondef(oid) AS f, proacl::text AS d FROM pg_proc "
            "WHERE proname IN ('creer_otp_signature', 'valider_otp_et_signer_devis')"
        )
    finally:
        await conn.close()
    return {lg["proname"]: (lg["f"], lg["d"]) for lg in lignes}


async def test_migration_0022_aller_retour(base_jetable: str) -> None:
    await alembic(base_jetable, "upgrade", "0021")
    avant = await _fonctions_otp(base_jetable)
    await alembic(base_jetable, "upgrade", "0022")
    apres = await _fonctions_otp(base_jetable)
    assert {n: f[1] for n, f in apres.items()} == {n: f[1] for n, f in avant.items()}  # droits
    assert all(apres[n][0] != avant[n][0] for n in avant)
    await alembic(base_jetable, "downgrade", "0021")
    assert await _fonctions_otp(base_jetable) == avant


def test_compose_relances_ne_recoit_que_app_user() -> None:
    compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
    service: dict[str, Any] = compose["services"]["relances"]
    assert "env_file" not in service and "ports" not in service
    assert service["profiles"] == ["jobs"]
    assert service["command"] == ["python", "-m", "app.modules.m8_jobs.relances"]
    environnement: dict[str, Any] = service["environment"]
    assert {c for c in environnement if c.startswith("DATABASE_URL")} == {"DATABASE_URL_APP"}
    contenu = " ".join(f"{cle}={valeur}" for cle, valeur in environnement.items())
    for interdit in ("auth_user", "backoffice_user", "rudder_owner", "JWT", "AI_"):
        assert interdit not in contenu
