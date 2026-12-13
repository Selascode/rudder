"""Back-office M7 (US-47, US-48, US-49, DEC-046).

* connexion de l'équipe : mot de passe + TOTP, rejeu refusé, membre désactivé exclu ;
* jetons cloisonnés : un jeton d'artisan n'ouvre pas le back-office, et inversement ;
  l'API publique ne monte aucune route /admin ;
* onboarding d'un pilote (compte, invitation 72 h, catalogue, logo), abonnement
  ACTIF <-> SUSPENDU avec blocage de la validation m5 ;
* chaque action de l'équipe est journalisée dans la même transaction ;
* métriques agrégées sans contenu métier ; droits SQL : `app_user` ne touche pas au
  back-office, `backoffice_user` ne lit ni contenu ni secret (migration 0010).
"""

import csv
import io
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import MissingSettingError, get_settings
from app.core.database import DbRole, get_sessionmaker, tenant_transaction
from app.core.erreurs_sql import sqlstate
from app.core.mail import get_email_sender
from app.core.security import create_access_token
from app.main import app as api_publique
from app.modules.m7_backoffice import app as module_app
from app.modules.m7_backoffice import membres, securite, totp
from app.modules.m7_backoffice import repository as repo
from app.modules.m7_backoffice.app import app as app_backoffice
from app.modules.m7_backoffice.service import _mediane_minutes, _ratio
from tests.conftest import OutboxEmailSender, RegistreComptes, ip_aleatoire, owner_transaction
from tests.test_m1_auth import (
    NOUVEAU_MOT_DE_PASSE,
    Compte,
    _compte_verifie,
    _login,
    _profil_complet,
)
from tests.test_m1_consentement import DICTEE
from tests.test_m2_ia import _ecrit
from tests.test_m5_devis import LIBRE, _client, _compte_pret, _devis, _liste, _ok

INSUFFICIENT_PRIVILEGE = "42501"
MOT_DE_PASSE_EQUIPE = "Equipe-Rudder-Solide-2026!"


@pytest.fixture(autouse=True)
def _totp_requis_en_test(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isole les tests back-office d'un `.env` local où BACKOFFICE_TOTP_REQUIS=false."""
    monkeypatch.setattr(get_settings(), "BACKOFFICE_TOTP_REQUIS", True)


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------


@dataclass
class MembreTest:
    id: UUID
    email: str
    nom: str
    secret: str
    auth: dict[str, str]


async def _supprimer_membres(*ids: UUID) -> None:
    async with owner_transaction() as s:
        await s.execute(
            text("DELETE FROM membre_equipe WHERE id = ANY(CAST(:ids AS uuid[]))"),
            {"ids": [str(i) for i in ids]},
        )


def _code(secret: str, decalage: int = 0) -> str:
    return totp.code(secret, totp.pas(datetime.now(UTC)) + decalage)


async def _connexion(bo: AsyncClient, email: str, secret: str, decalage: int = 0) -> Any:
    return await bo.post(
        "/admin/connexion",
        json={
            "email": email,
            "mot_de_passe": MOT_DE_PASSE_EQUIPE,
            "code_totp": _code(secret, decalage),
        },
    )


async def _nouveau_membre(bo: AsyncClient, nom: str = "Camille (équipe)") -> MembreTest:
    email = f"equipe-{uuid4().hex[:10]}@rudder-tests.example.com"
    secret = await membres.creer(email, nom, MOT_DE_PASSE_EQUIPE)
    async with owner_transaction() as s:
        membre_id = (
            await s.execute(text("SELECT id FROM membre_equipe WHERE email = :e"), {"e": email})
        ).scalar_one()
    resp = await _connexion(bo, email, secret)
    assert resp.status_code == 200, resp.text
    auth = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    return MembreTest(membre_id, email, nom, secret, auth)


@pytest.fixture
async def bo(outbox: OutboxEmailSender) -> AsyncIterator[AsyncClient]:
    """Client HTTP de l'application du back-office (emails capturés dans `outbox`)."""
    app_backoffice.dependency_overrides[get_email_sender] = lambda: outbox
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app_backoffice, client=(ip_aleatoire(), 4242)),
            base_url="http://backoffice.test",
        ) as c:
            yield c
    finally:
        app_backoffice.dependency_overrides.pop(get_email_sender, None)


@pytest.fixture
async def membre(bo: AsyncClient) -> AsyncIterator[MembreTest]:
    m = await _nouveau_membre(bo)
    try:
        yield m
    finally:
        await _supprimer_membres(m.id)


async def _journal(entreprise_id: UUID | str) -> list[dict[str, Any]]:
    async with owner_transaction() as s:
        lignes = await s.execute(
            text(
                "SELECT acteur_type, acteur_id, action, details FROM journal_administration "
                "WHERE entreprise_id = :e ORDER BY horodatage, id"
            ),
            {"e": str(entreprise_id)},
        )
        return [dict(lg._mapping) for lg in lignes]


async def _creer_pilote(
    bo: AsyncClient, membre: MembreTest, registre: RegistreComptes, **entreprise: object
) -> tuple[str, dict[str, Any]]:
    email = registre.nouvel_email()
    resp = await bo.post(
        "/admin/pilotes",
        json={"email": email, "prenom": "Jean", "nom": "Dupont", "entreprise": entreprise},
        headers=membre.auth,
    )
    assert resp.status_code == 201, resp.text
    corps = resp.json()
    registre.entreprises.append(corps["pilote"]["entreprise_id"])
    return email, corps["pilote"]


def _csv(*lignes: str) -> bytes:
    en_tete = "designation;type_ligne;unite;prix_unitaire_ht\r\n"
    return (en_tete + "".join(f"{lg}\r\n" for lg in lignes)).encode("utf-8")


def _png() -> bytes:
    sortie = io.BytesIO()
    Image.new("RGB", (300, 120), (31, 138, 114)).save(sortie, "PNG")
    return sortie.getvalue()


# ---------------------------------------------------------------------------
# TOTP (RFC 6238, annexe B : SHA-1, secret ASCII « 12345678901234567890 »)
# ---------------------------------------------------------------------------

SECRET_RFC = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


@pytest.mark.parametrize(
    ("instant", "attendu"),
    [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (2000000000, "279037")],
)
def test_totp_vecteurs_rfc6238(instant: int, attendu: str) -> None:
    moment = datetime.fromtimestamp(instant, UTC)
    assert totp.code(SECRET_RFC, totp.pas(moment)) == attendu
    assert totp.verifier(SECRET_RFC, attendu, maintenant=moment) == totp.pas(moment)


def test_totp_fenetre_et_formats() -> None:
    moment = datetime.fromtimestamp(1234567890, UTC)
    courant = totp.pas(moment)
    for decalage in (-1, 1):
        code = totp.code(SECRET_RFC, courant + decalage)
        assert totp.verifier(SECRET_RFC, code, maintenant=moment) == courant + decalage
    hors_fenetre = totp.code(SECRET_RFC, courant + 2)
    assert totp.verifier(SECRET_RFC, hors_fenetre, maintenant=moment) is None
    assert totp.verifier(SECRET_RFC, "005 924", maintenant=moment) == courant
    for invalide in ("", "12345", "1234567", "abcdef"):
        assert totp.verifier(SECRET_RFC, invalide, maintenant=moment) is None
    secret = totp.generer_secret()
    assert len(secret) == 32 and "=" not in secret
    uri = totp.uri_provisionnement(secret, "a@rudder.fr")
    assert uri.startswith("otpauth://totp/") and f"secret={secret}" in uri


# ---------------------------------------------------------------------------
# Connexion de l'équipe (MFA obligatoire)
# ---------------------------------------------------------------------------


async def test_connexion_exige_mot_de_passe_et_code(bo: AsyncClient, membre: MembreTest) -> None:
    moi = await bo.get("/admin/moi", headers=membre.auth)
    assert moi.status_code == 200
    assert moi.json() == {"id": str(membre.id), "nom_affiche": membre.nom}

    refus = [
        {"email": membre.email, "mot_de_passe": "mauvais", "code_totp": _code(membre.secret, 1)},
        {"email": membre.email, "mot_de_passe": MOT_DE_PASSE_EQUIPE, "code_totp": "000000"},
        {
            "email": "inconnu@rudder-tests.example.com",
            "mot_de_passe": MOT_DE_PASSE_EQUIPE,
            "code_totp": _code(membre.secret, 1),
        },
    ]
    for corps in refus:
        resp = await bo.post("/admin/connexion", json=corps)
        assert resp.status_code == 401
        assert resp.json()["detail"] == "Identifiants ou code invalides"
    sans_code = {"email": membre.email, "mot_de_passe": MOT_DE_PASSE_EQUIPE}
    assert (await bo.post("/admin/connexion", json=sans_code)).status_code == 401


async def test_code_totp_deja_utilise_refuse(bo: AsyncClient, membre: MembreTest) -> None:
    # La fixture s'est connectée avec le code du pas courant : il ne se rejoue pas.
    assert (await _connexion(bo, membre.email, membre.secret)).status_code == 401
    assert (await _connexion(bo, membre.email, membre.secret, -1)).status_code == 401
    assert (await _connexion(bo, membre.email, membre.secret, 1)).status_code == 200
    assert (await _connexion(bo, membre.email, membre.secret, 1)).status_code == 401


async def test_membre_desactive_perd_l_acces(bo: AsyncClient, membre: MembreTest) -> None:
    assert await membres.desactiver(membre.email) is True
    assert (await bo.get("/admin/moi", headers=membre.auth)).status_code == 401
    assert (await _connexion(bo, membre.email, membre.secret, 1)).status_code == 401
    assert await membres.desactiver(membre.email) is False


async def test_jetons_cloisonnes_entre_api_et_back_office(
    bo: AsyncClient, client: AsyncClient, membre: MembreTest
) -> None:
    jeton_artisan, _ = create_access_token(uuid4(), uuid4(), "PROPRIETAIRE")
    artisan = {"Authorization": f"Bearer {jeton_artisan}"}
    assert (await bo.get("/admin/moi", headers=artisan)).status_code == 401
    assert (await client.get("/me", headers=membre.auth)).status_code == 401

    # Bonnes revendications mais signé avec le secret de l'API publique : refusé.
    secret_public = get_settings().JWT_SECRET_KEY
    assert secret_public is not None
    maintenant = datetime.now(UTC)
    forge = jwt.encode(
        {
            "sub": str(membre.id),
            "typ": securite.TYPE_JETON,
            "aud": securite.AUDIENCE,
            "iat": maintenant,
            "exp": maintenant + timedelta(minutes=5),
        },
        secret_public.get_secret_value(),
        algorithm="HS256",
    )
    assert (
        await bo.get("/admin/moi", headers={"Authorization": f"Bearer {forge}"})
    ).status_code == 401
    # Jeton expiré.
    expire, _ = securite.creer_jeton(membre.id, maintenant=maintenant - timedelta(hours=2))
    assert (
        await bo.get("/admin/moi", headers={"Authorization": f"Bearer {expire}"})
    ).status_code == 401
    assert (await bo.get("/admin/pilotes")).status_code == 401


def _operations(application: Any) -> list[tuple[str, str]]:
    """(méthode, chemin) de chaque route publiée ; les routers inclus sont regroupés depuis
    FastAPI 0.165 (`_IncludedRouter`) : le schéma OpenAPI les énumère tous."""
    return [
        (methode.upper(), chemin)
        for chemin, operations in application.openapi()["paths"].items()
        for methode in operations
    ]


def test_routes_du_back_office_toutes_sous_admin() -> None:
    operations = _operations(app_backoffice)
    assert len(operations) >= 12
    assert all(c.startswith("/admin/") or c == "/health" for _, c in operations)
    assert not any(c.startswith("/admin") for _, c in _operations(api_publique))


async def test_api_publique_repond_404_sur_chaque_route_admin(client: AsyncClient) -> None:
    for methode, chemin in _operations(app_backoffice):
        if chemin == "/health":
            continue
        url = chemin.replace("{entreprise_id}", str(uuid4()))
        resp = await client.request(methode, url)
        assert resp.status_code == 404, f"{methode} {url} exposé par l'API publique"


def test_configuration_du_secret_controlee(monkeypatch: pytest.MonkeyPatch) -> None:
    reglages = get_settings()
    module_app.verifier_configuration()  # secret de test : valide
    monkeypatch.setattr(reglages, "BACKOFFICE_JWT_SECRET", None)
    with pytest.raises(MissingSettingError, match="BACKOFFICE_JWT_SECRET"):
        module_app.verifier_configuration()
    monkeypatch.setattr(reglages, "BACKOFFICE_JWT_SECRET", SecretStr("court"))
    with pytest.raises(MissingSettingError, match="32 caractères"):
        module_app.verifier_configuration()
    monkeypatch.setattr(reglages, "JWT_SECRET_KEY", SecretStr("x" * 40))
    monkeypatch.setattr(reglages, "BACKOFFICE_JWT_SECRET", SecretStr("x" * 40))
    with pytest.raises(MissingSettingError, match="différer"):
        module_app.verifier_configuration()


# ---------------------------------------------------------------------------
# Onboarding d'un pilote (US-47, doc 04 flux 8)
# ---------------------------------------------------------------------------


async def test_onboarding_invitation_activation_et_journal(
    bo: AsyncClient,
    client: AsyncClient,
    membre: MembreTest,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
) -> None:
    email, pilote = await _creer_pilote(bo, membre, registre, **_profil_complet())
    assert pilote["profil_complet"] is True
    assert pilote["en_attente_activation"] is True
    assert pilote["statut_abonnement"] == "ACTIF"
    assert (pilote["contact_email"], pilote["contact_nom"]) == (email, "Dupont")
    invitation = outbox.sent[-1]
    assert invitation.to == email and invitation.subject == "Votre compte Rudder est prêt"
    assert "&invitation=1" in invitation.text and "72 heures" in invitation.text

    # Tant que le mot de passe n'est pas choisi, aucune connexion possible.
    assert (await _login(client, email, "PENDING_ACTIVATION")).status_code == 401

    # Renvoi : le premier lien est invalidé.
    premier = outbox.dernier_jeton(email)
    resp = await bo.post(
        f"/admin/pilotes/{pilote['entreprise_id']}/invitation", headers=membre.auth
    )
    assert resp.status_code == 200 and resp.json() == {"invitation_envoyee_a": email}
    second = outbox.dernier_jeton(email)
    assert premier != second
    corps = {"token": premier, "nouveau_mot_de_passe": NOUVEAU_MOT_DE_PASSE}
    assert (await client.post("/auth/reset-password", json=corps)).status_code == 400
    corps["token"] = second
    assert (await client.post("/auth/reset-password", json=corps)).status_code == 200
    connexion = await _login(client, email, NOUVEAU_MOT_DE_PASSE)
    assert connexion.status_code == 200
    # Première connexion : aucun consentement ; la PWA fait accepter CGU et politique (US-42).
    artisan = {"Authorization": f"Bearer {connexion.json()['access_token']}"}
    assert await _liste(await client.get("/consentements", headers=artisan)) == []
    for type_consentement in ("CGU", "POLITIQUE_CONFIDENTIALITE"):
        corps_consentement = {"type_consentement": type_consentement, "version_document": "2026-11"}
        resp = await client.post("/consentements", json=corps_consentement, headers=artisan)
        assert resp.status_code == 201

    fiche = await _ok(
        await bo.get(f"/admin/pilotes/{pilote['entreprise_id']}", headers=membre.auth)
    )
    assert fiche["en_attente_activation"] is False
    resp = await bo.post(
        f"/admin/pilotes/{pilote['entreprise_id']}/invitation", headers=membre.auth
    )
    assert resp.status_code == 409

    journal = await _journal(pilote["entreprise_id"])
    assert [(j["acteur_type"], j["acteur_id"], j["action"]) for j in journal] == [
        ("EQUIPE", membre.id, "ONBOARDING_PILOTE"),
        ("EQUIPE", membre.id, "INVITATION_PILOTE"),
    ]
    # Ni email, ni nom, ni SIRET dans le journal : l'entreprise et l'auteur suffisent.
    assert journal[0]["details"] == {"profil_complet": True}


async def test_onboarding_refuse_doublons_et_profil_incoherent(
    bo: AsyncClient, membre: MembreTest, registre: RegistreComptes
) -> None:
    profil = _profil_complet()
    email, _ = await _creer_pilote(bo, membre, registre, **profil)
    resp = await bo.post("/admin/pilotes", json={"email": email.upper()}, headers=membre.auth)
    assert resp.status_code == 409
    autre = registre.nouvel_email()
    resp = await bo.post(
        "/admin/pilotes",
        json={"email": autre, "entreprise": {"siret": profil["siret"]}},
        headers=membre.auth,
    )
    assert resp.status_code == 409 and resp.json()["detail"] == "Ce SIRET est déjà utilisé"
    resp = await bo.post(
        "/admin/pilotes",
        json={
            "email": autre,
            "entreprise": {"regime_tva": "FRANCHISE_BASE", "taux_tva_defaut": "20"},
        },
        headers=membre.auth,
    )
    assert resp.status_code == 422
    # Champs réservés : ni statut d'abonnement ni logo libre à la création.
    for interdit in ({"statut_abonnement": "SUSPENDU"}, {"logo_url": "http://169.254.169.254/"}):
        resp = await bo.post(
            "/admin/pilotes", json={"email": autre, "entreprise": interdit}, headers=membre.auth
        )
        assert resp.status_code == 422
    async with owner_transaction() as s:
        restes = (
            await s.execute(text("SELECT count(*) FROM utilisateur WHERE email = :e"), {"e": autre})
        ).scalar_one()
    assert restes == 0  # rien n'a été créé par les tentatives refusées


async def test_catalogue_et_logo_du_pilote_journalises(
    bo: AsyncClient, membre: MembreTest, registre: RegistreComptes
) -> None:
    _, pilote = await _creer_pilote(bo, membre, registre, nom_commercial="Pilote catalogue")
    _, voisin = await _creer_pilote(bo, membre, registre, nom_commercial="Pilote voisin")
    fichier = _csv(
        "Pose de carrelage;MAIN_OEUVRE;M2;45,00", "Forfait SDB;FORFAIT;FORFAIT;", "x;?;?;"
    )
    for cible in (pilote, voisin):
        resp = await bo.post(
            f"/admin/pilotes/{cible['entreprise_id']}/catalogue",
            files={"fichier": ("catalogue.csv", fichier, "text/csv")},
            headers=membre.auth,
        )
        corps = await _ok(resp)
        assert (corps["nb_importees"], corps["nb_mises_a_jour"], len(corps["erreurs"])) == (2, 0, 1)
    # Ré-import chez le pilote : mise à jour chez lui seulement (cloisonnement de l'import).
    resp = await bo.post(
        f"/admin/pilotes/{pilote['entreprise_id']}/catalogue",
        files={
            "fichier": ("catalogue.csv", _csv("Pose de carrelage;MAIN_OEUVRE;M2;52"), "text/csv")
        },
        headers=membre.auth,
    )
    assert (await _ok(resp))["nb_mises_a_jour"] == 1
    async with owner_transaction() as s:
        prix: dict[UUID, Decimal] = dict(
            (
                await s.execute(
                    text(
                        "SELECT entreprise_id, prix_unitaire_ht FROM prestation_catalogue "
                        "WHERE designation = 'Pose de carrelage' AND entreprise_id = ANY(:ids)"
                    ),
                    {"ids": [UUID(pilote["entreprise_id"]), UUID(voisin["entreprise_id"])]},
                )
            ).all()
        )
    assert prix == {
        UUID(pilote["entreprise_id"]): Decimal("52.00"),
        UUID(voisin["entreprise_id"]): Decimal("45.00"),
    }
    fiche = await _ok(
        await bo.get(f"/admin/pilotes/{pilote['entreprise_id']}", headers=membre.auth)
    )
    assert fiche["nb_prestations"] == 2

    resp = await bo.put(
        f"/admin/pilotes/{pilote['entreprise_id']}/logo",
        files={"fichier": ("logo.png", _png(), "image/png")},
        headers=membre.auth,
    )
    assert resp.status_code == 200, resp.text
    resp = await bo.put(
        f"/admin/pilotes/{pilote['entreprise_id']}/logo",
        files={"fichier": ("logo.png", b"pas une image", "image/png")},
        headers=membre.auth,
    )
    assert resp.status_code == 415  # refusé : rien n'est journalisé pour cette tentative

    journal = await _journal(pilote["entreprise_id"])
    assert [j["action"] for j in journal] == [
        "ONBOARDING_PILOTE",
        "CATALOGUE_PILOTE",
        "CATALOGUE_PILOTE",
        "LOGO_PILOTE",
    ]
    assert journal[1]["details"] == {"nb_importees": 2, "nb_mises_a_jour": 0, "nb_erreurs": 1}
    assert "carrelage" not in str(journal).lower()  # jamais de désignation ni de prix


async def test_pilote_inconnu_404_sans_journal(bo: AsyncClient, membre: MembreTest) -> None:
    inconnu = uuid4()
    for methode, chemin, corps in (
        ("GET", f"/admin/pilotes/{inconnu}", None),
        ("POST", f"/admin/pilotes/{inconnu}/invitation", None),
        ("PATCH", f"/admin/entreprises/{inconnu}/abonnement", {"statut": "SUSPENDU"}),
    ):
        resp = await bo.request(methode, chemin, headers=membre.auth, json=corps)
        assert resp.status_code == 404, chemin
    assert await _journal(inconnu) == []


# ---------------------------------------------------------------------------
# Abonnement (US-49) et blocage de la validation (m5)
# ---------------------------------------------------------------------------


async def test_suspension_bloque_la_validation_puis_reactivation(
    bo: AsyncClient,
    client: AsyncClient,
    membre: MembreTest,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    cli = await _client(client, compte)
    d = await _devis(
        client, compte, client_id=cli["id"], lignes=[{**LIBRE, "prix_unitaire_ht": "100.00"}]
    )
    url = f"/admin/entreprises/{compte.entreprise_id}/abonnement"

    resp = await bo.patch(
        url, json={"statut": "SUSPENDU", "motif": "Facture impayée"}, headers=membre.auth
    )
    assert (await _ok(resp)) == {
        "entreprise_id": str(compte.entreprise_id),
        "ancien_statut": "ACTIF",
        "statut_abonnement": "SUSPENDU",
    }
    assert (
        await bo.patch(url, json={"statut": "SUSPENDU"}, headers=membre.auth)
    ).status_code == 409

    lu = await _ok(await client.get(f"/devis/{d['id']}", headers=compte.auth))
    assert lu["blocages_validation"] == [
        "Abonnement suspendu : contactez Rudder pour le réactiver."
    ]
    resp = await client.post(f"/devis/{d['id']}/valider", headers=compte.auth)
    assert resp.status_code == 409
    assert "Abonnement suspendu" in resp.json()["detail"]
    # Le verrou SQL tient même si m5 ne contrôlait plus : valider_devis() refuse.
    with pytest.raises(DBAPIError):
        async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
            await s.execute(text("SELECT valider_devis(:id)"), {"id": d["id"]})

    fiche = await _ok(await bo.get(f"/admin/pilotes/{compte.entreprise_id}", headers=membre.auth))
    changement = fiche["dernier_changement_abonnement"]
    assert (changement["ancien_statut"], changement["nouveau_statut"]) == ("ACTIF", "SUSPENDU")
    assert (changement["motif"], changement["par"]) == ("Facture impayée", membre.nom)

    resp = await bo.patch(url, json={"statut": "ACTIF"}, headers=membre.auth)
    assert (await _ok(resp))["statut_abonnement"] == "ACTIF"
    valide = await _ok(await client.post(f"/devis/{d['id']}/valider", headers=compte.auth))
    assert valide["statut"] == "VALIDE"

    journal = await _journal(compte.entreprise_id)
    assert [(j["action"], j["acteur_id"], j["details"]) for j in journal] == [
        (
            "CHANGEMENT_ABONNEMENT",
            membre.id,
            {"ancien_statut": "ACTIF", "nouveau_statut": "SUSPENDU", "motif": "Facture impayée"},
        ),
        (
            "CHANGEMENT_ABONNEMENT",
            membre.id,
            {"ancien_statut": "SUSPENDU", "nouveau_statut": "ACTIF", "motif": None},
        ),
    ]


async def test_abonnement_cloture_ou_statut_libre_refuses(
    bo: AsyncClient,
    client: AsyncClient,
    membre: MembreTest,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    url = f"/admin/entreprises/{compte.entreprise_id}/abonnement"
    for statut in ("CLOTURE", "ESSAI", ""):
        assert (
            await bo.patch(url, json={"statut": statut}, headers=membre.auth)
        ).status_code == 422
    async with owner_transaction() as s:
        await s.execute(
            text(
                "UPDATE entreprise SET statut_abonnement = 'CLOTURE', cloture_le = now() "
                "WHERE id = :e"
            ),
            {"e": compte.entreprise_id},
        )
    assert (await bo.patch(url, json={"statut": "ACTIF"}, headers=membre.auth)).status_code == 409
    resp = await bo.post(
        f"/admin/pilotes/{compte.entreprise_id}/catalogue",
        files={"fichier": ("c.csv", _csv("Plinthes;FOURNITURE;ML;8"), "text/csv")},
        headers=membre.auth,
    )
    assert resp.status_code == 409
    assert await _journal(compte.entreprise_id) == []


async def test_action_et_journal_atomiques(
    bo: AsyncClient,
    client: AsyncClient,
    membre: MembreTest,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Si l'entrée de journal échoue, l'action est annulée : aucune action sans trace."""
    compte = await _compte_pret(client, outbox, registre)

    async def journal_en_panne(*_: object, **__: object) -> None:
        raise RuntimeError("journal indisponible")

    monkeypatch.setattr(repo, "journaliser", journal_en_panne)
    with pytest.raises(RuntimeError):
        await bo.patch(
            f"/admin/entreprises/{compte.entreprise_id}/abonnement",
            json={"statut": "SUSPENDU"},
            headers=membre.auth,
        )
    me = await _ok(await client.get("/me", headers=compte.auth))
    assert me["entreprise"]["statut_abonnement"] == "ACTIF"


# ---------------------------------------------------------------------------
# Journal : lecture, filtres, export CSV
# ---------------------------------------------------------------------------


async def test_journal_filtre_et_export_csv(
    bo: AsyncClient,
    client: AsyncClient,
    membre: MembreTest,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    url = f"/admin/entreprises/{compte.entreprise_id}/abonnement"
    motif = '=HYPERLINK("http://evil.example")'
    await _ok(await bo.patch(url, json={"statut": "SUSPENDU", "motif": motif}, headers=membre.auth))

    params = {"entreprise_id": str(compte.entreprise_id), "acteur_type": "EQUIPE"}
    entrees = await _liste(await bo.get("/admin/journal", params=params, headers=membre.auth))
    assert [(e["action"], e["acteur"], e["nom_commercial"]) for e in entrees] == [
        ("CHANGEMENT_ABONNEMENT", membre.nom, "Dupont Plomberie")
    ]
    resp = await bo.get("/admin/journal/export", params=params, headers=membre.auth)
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/csv")
    lignes = list(csv.reader(io.StringIO(resp.text), delimiter=";"))
    assert lignes[0][0] == "horodatage" and len(lignes) == 2
    assert lignes[1][6].startswith("{") and "HYPERLINK" in lignes[1][6]  # dans le JSON, inerte
    assert all(not cellule.startswith("=") for cellule in lignes[1])
    assert (
        await bo.get("/admin/journal", params={"limite": 0}, headers=membre.auth)
    ).status_code == 422


# ---------------------------------------------------------------------------
# Métriques (US-48) : agrégées, sans contenu métier
# ---------------------------------------------------------------------------

SENTINELLES = (
    "SENTINELLE-CLIENT-7Q",
    "SENTINELLE-LIGNE-7Q",
    "SENTINELLE-DICTEE-7Q",
    "SENTINELLE-ERREUR-7Q",
)


async def test_metriques_agregees_sans_contenu(
    bo: AsyncClient,
    client: AsyncClient,
    membre: MembreTest,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
) -> None:
    compte: Compte = await _compte_pret(client, outbox, registre)
    await _ok(await client.post("/consentements", json=DICTEE, headers=compte.auth), 201)
    prete = (await _ecrit(client, compte, texte=f"{SENTINELLES[2]} : 3 prises")).json()
    en_erreur = (await _ecrit(client, compte, texte=SENTINELLES[2])).json()
    cli = await _client(client, compte, nom_ou_raison_sociale=SENTINELLES[0])
    ligne = {**LIBRE, "designation": SENTINELLES[1], "prix_unitaire_ht": "1234.56"}
    d = await _devis(client, compte, client_id=cli["id"], lignes=[ligne])
    async with owner_transaction() as s:
        await s.execute(
            text(
                "UPDATE demande_source SET statut = 'PRET', "
                "created_at = now() - interval '90 minutes' WHERE id = :id"
            ),
            {"id": prete["id"]},
        )
        await s.execute(
            text("UPDATE demande_source SET statut = 'ERREUR', erreur_message = :m WHERE id = :id"),
            {"id": en_erreur["id"], "m": SENTINELLES[3]},
        )
        await s.execute(
            text("UPDATE devis SET demande_source_id = :dem WHERE id = :id"),
            {"dem": prete["id"], "id": d["id"]},
        )
    v1 = await _ok(await client.post(f"/devis/{d['id']}/valider", headers=compte.auth))
    async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
        await s.execute(text("UPDATE devis SET statut = 'ENVOYE' WHERE id = :id"), {"id": v1["id"]})
    v2 = await _ok(
        await client.post(f"/devis/{v1['id']}/nouvelle-version", headers=compte.auth), 201
    )
    await _ok(await client.post(f"/devis/{v2['id']}/valider", headers=compte.auth))
    async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
        await s.execute(text("UPDATE devis SET statut = 'ENVOYE' WHERE id = :id"), {"id": v2["id"]})

    resp = await bo.get("/admin/metriques", params={"jours": 30}, headers=membre.auth)
    corps = await _ok(resp)
    ligne_pilote = next(
        p for p in corps["pilotes"] if p["entreprise_id"] == str(compte.entreprise_id)
    )
    assert {
        k: ligne_pilote[k]
        for k in (
            "dictees_ecrites",
            "dictees_vocales",
            "dictees_en_erreur",
            "taux_erreur_ia",
            "devis_crees",
            "devis_valides",
            "devis_envoyes",
            "corrections_par_devis_envoye",
        )
    } == {
        "dictees_ecrites": 2,
        "dictees_vocales": 0,
        "dictees_en_erreur": 1,
        "taux_erreur_ia": "0.50",
        "devis_crees": 2,
        "devis_valides": 2,
        "devis_envoyes": 2,
        "corrections_par_devis_envoye": "1.00",
    }
    # v1 et v2 viennent de la même dictée : délai jusqu'au PREMIER envoi, ~90 minutes.
    assert (
        Decimal("90") <= Decimal(ligne_pilote["delai_median_dictee_envoi_minutes"]) < Decimal("95")
    )
    assert corps["utilisateurs"] >= 1 and corps["entreprises_par_statut"]["ACTIF"] >= 1

    pilotes = await _liste(
        await bo.get("/admin/pilotes", params={"recherche": "dupont plomb"}, headers=membre.auth)
    )
    assert any(
        p["entreprise_id"] == str(compte.entreprise_id) and p["devis_30j"] == 2 for p in pilotes
    )
    reponses = [
        resp.text,
        (await bo.get("/admin/pilotes", headers=membre.auth)).text,
        (await bo.get(f"/admin/pilotes/{compte.entreprise_id}", headers=membre.auth)).text,
        (await bo.get("/admin/journal", headers=membre.auth)).text,
    ]
    for reponse in reponses:
        for interdit in (*SENTINELLES, "1234.56", "1481.47", "3 prises"):
            assert interdit not in reponse


async def test_metriques_sans_activite_et_bornes(bo: AsyncClient, membre: MembreTest) -> None:
    for jours in (0, 366):
        assert (
            await bo.get("/admin/metriques", params={"jours": jours}, headers=membre.auth)
        ).status_code == 422
    corps = await _ok(await bo.get("/admin/metriques", params={"jours": 1}, headers=membre.auth))
    assert corps["periode_jours"] == 1


def test_mediane_et_ratios_en_decimal() -> None:
    assert _mediane_minutes([]) is None
    assert _mediane_minutes([600]) == Decimal("10.00")
    assert _mediane_minutes([60, 120, 7200]) == Decimal("2.00")
    assert _mediane_minutes([60, 61]) == Decimal("1.01")  # 60,5 s -> 1,008 min -> 1,01
    assert _ratio(1, 3) == Decimal("0.33") and _ratio(2, 3) == Decimal("0.67")
    assert _ratio(1, 0) is None


# ---------------------------------------------------------------------------
# Droits SQL (RG_06, migration 0010)
# ---------------------------------------------------------------------------


async def _refuse_sous(role: DbRole, sql: str, **params: object) -> None:
    with pytest.raises(DBAPIError) as exc:
        async with get_sessionmaker(role)() as s, s.begin():
            await s.execute(text(sql), params)
    assert sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE, sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT count(*) FROM membre_equipe",
        "INSERT INTO membre_equipe (email, nom_affiche, password_hash, totp_secret) "
        "VALUES ('x@y.z', 'x', 'x', 'x')",
        "SELECT count(*) FROM journal_administration",
        "INSERT INTO journal_administration (entreprise_id, acteur_type, action) "
        "VALUES (gen_random_uuid(), 'EQUIPE', 'X')",
        "UPDATE entreprise SET statut_abonnement = 'SUSPENDU'",
        "SELECT * FROM comptes_en_attente(ARRAY[]::uuid[])",
        "SELECT * FROM dictees_a_purger(NULL, 1, NULL)",
        "SELECT * FROM effacer_dictee(gen_random_uuid())",
    ],
)
async def test_app_user_ne_touche_pas_au_back_office(
    sql: str, client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    with pytest.raises(DBAPIError) as exc:
        async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
            await s.execute(text(sql))
    assert sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE, sql
    await _refuse_sous(DbRole.AUTH, sql)


# Contenu de l'artisan et de ses clients, montants et secrets : illisibles par le back-office.
CONTENU_ILLISIBLE = [
    ("client", "nom_ou_raison_sociale"),
    ("client", "adresse_facturation"),
    ("chantier", "adresse_chantier"),
    ("devis", "objet"),
    ("devis", "total_ttc"),
    ("devis", "snapshot_legal"),
    ("ligne_devis", "designation"),
    ("ligne_devis", "prix_unitaire_ht"),
    ("devis_total_tva", "montant_tva"),
    ("piece_jointe_note", "texte_note"),
    ("envoi_devis", "destinataire"),
    ("lien_partage_devis", "token_hash"),
    ("demande_source", "erreur_message"),
    ("demande_source", "client_cite"),  # 0011 (DEC-049)
    ("demande_source", "type_client_cite"),
    ("demande_source", "adresse_citee"),
    ("enregistrement_vocal", "transcription_texte"),
    ("saisie_ecrite", "texte_saisi"),
    # signalement_ia.objet et .commentaire ouverts en lecture à backoffice_user par 0012 (US-12).
    ("utilisateur", "password_hash"),
    ("jeton_authentification", "token_hash"),
    ("session_auth", "token_hash"),
    ("consentement_utilisateur", "ip_hash"),
]


@pytest.mark.parametrize(("table", "colonne"), CONTENU_ILLISIBLE)
async def test_backoffice_ne_lit_aucun_contenu(table: str, colonne: str) -> None:
    await _refuse_sous(DbRole.BACKOFFICE, f"SELECT {colonne} FROM {table} LIMIT 1")
    await _refuse_sous(DbRole.BACKOFFICE, f"SELECT * FROM {table} LIMIT 1")


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE client SET actif = actif",
        "DELETE FROM ligne_devis WHERE false",
        "UPDATE devis SET statut = statut WHERE false",
        "INSERT INTO saisie_ecrite (id, entreprise_id, texte_saisi) "
        "VALUES (gen_random_uuid(), gen_random_uuid(), 'x')",
        "UPDATE enregistrement_vocal SET transcription_texte = NULL",
        "UPDATE journal_administration SET action = 'X'",
        "DELETE FROM membre_equipe",
    ],
)
async def test_backoffice_n_ecrit_pas_le_contenu(sql: str) -> None:
    await _refuse_sous(DbRole.BACKOFFICE, sql)


async def test_backoffice_compte_sans_lire() -> None:
    """Les colonnes de comptage restent lisibles (métriques, purge M8)."""
    async with get_sessionmaker(DbRole.BACKOFFICE)() as s, s.begin():
        for sql in (
            "SELECT count(*) FILTER (WHERE envoye_le IS NOT NULL) FROM devis",
            "SELECT count(*) FROM demande_source WHERE statut = 'ERREUR'",
            "SELECT count(*) FROM ligne_devis WHERE prix_a_renseigner",
            "SELECT count(*) FROM prestation_catalogue",
            "SELECT count(*) FROM utilisateur WHERE email IS NOT NULL",
        ):
            await s.execute(text(sql))
