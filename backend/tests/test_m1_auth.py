"""m1_auth : parcours complet, erreurs, protections de colonnes et isolation RLS.

Nécessite la base Docker locale migrée (`alembic upgrade head`, révisions 0001 et 0002).
Les emails sont capturés en mémoire (`outbox`) : aucune dépendance à Mailpit.
"""

import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from httpx import AsyncClient, Response
from sqlalchemy import CursorResult, text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.database import (
    DbRole,
    get_sessionmaker,
    tenant_transaction,
)
from app.core.mail import SmtpEmailSender, build_message, verification_email
from app.core.security import create_access_token, sha256_hex
from app.modules.m1_auth.constants import (
    CGU_VERSION,
    POLITIQUE_CONFIDENTIALITE_VERSION,
    REFRESH_COOKIE_NAME,
)
from tests.conftest import OutboxEmailSender, RegistreComptes, owner_transaction

MOT_DE_PASSE = "Maçon-Solide-2026!"
NOUVEAU_MOT_DE_PASSE = "Plombier-Costaud-2027!"
INSUFFICIENT_PRIVILEGE = "42501"


def _siret() -> str:
    return "".join(random.choices("0123456789", k=14))


def _profil_complet() -> dict[str, object]:
    return {
        "nom_commercial": "Dupont Plomberie",
        "forme_juridique": "EI",
        "siret": _siret(),
        "immatriculation_registre": "RM Lyon 123 456 789",
        "adresse_siege": "1 rue des Artisans, 69001 Lyon",
        "email_contact": "contact@dupont-plomberie.example.com",
        "telephone_contact": "0472000000",
        "iban_rib": "FR7630006000011234567890189",
        "conditions_paiement_defaut": "30 % à la commande, solde à réception",
        "regime_tva": "ASSUJETTI",
        "taux_tva_defaut": "20.00",
        "numero_tva_intracom": "FR12345678901",
        "soumis_decennale": True,
        "decennale_assureur": "AXA France",
        "decennale_assureur_adresse": "313 Terrasses de l'Arche, 92727 Nanterre",
        "decennale_numero": "POL-2026-0042",
        "decennale_zone": "France métropolitaine",
    }


@dataclass
class Compte:
    email: str
    mot_de_passe: str
    access_token: str
    refresh_token: str
    entreprise_id: UUID
    utilisateur_id: UUID

    @property
    def auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}


def _refresh_cookie(resp: Response) -> str:
    """Valeur du cookie de refresh posé par la réponse (lu dans Set-Cookie)."""
    for header in resp.headers.get_list("set-cookie"):
        if header.startswith(f"{REFRESH_COOKIE_NAME}="):
            return header.split(";", 1)[0].split("=", 1)[1]
    raise AssertionError("cookie de refresh absent")


def _cookie(token: str) -> dict[str, str]:
    return {"Cookie": f"{REFRESH_COOKIE_NAME}={token}"}


async def _inscrire(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes, **extra: object
) -> tuple[str, str]:
    email = registre.nouvel_email()
    resp = await client.post(
        "/auth/register",
        json={
            "email": email,
            "password": MOT_DE_PASSE,
            "nom": "Dupont",
            "prenom": "Marc",
            "accepte_cgu": True,
            "accepte_politique_confidentialite": True,
            **extra,
        },
        headers={"User-Agent": "pytest-m1/1.0"},
    )
    assert resp.status_code == 201, resp.text
    return email, outbox.dernier_jeton(email)


async def _login(client: AsyncClient, email: str, mot_de_passe: str = MOT_DE_PASSE) -> Response:
    resp = await client.post("/auth/login", json={"email": email, "password": mot_de_passe})
    client.cookies.clear()  # les cookies sont passés explicitement (Path=/auth, HttpOnly)
    return resp


async def _compte_verifie(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    email, token = await _inscrire(client, outbox, registre)
    assert (await client.post("/auth/verify-email", json={"token": token})).status_code == 200
    resp = await _login(client, email)
    assert resp.status_code == 200, resp.text
    me = (
        await client.get("/me", headers={"Authorization": f"Bearer {resp.json()['access_token']}"})
    ).json()
    registre.entreprises.append(me["entreprise"]["id"])
    return Compte(
        email=email,
        mot_de_passe=MOT_DE_PASSE,
        access_token=resp.json()["access_token"],
        refresh_token=_refresh_cookie(resp),
        entreprise_id=UUID(me["entreprise"]["id"]),
        utilisateur_id=UUID(me["utilisateur"]["id"]),
    )


async def _sql_proprietaire(sql: str, **params: object) -> None:
    """Préparation de test sous le rôle propriétaire (backoffice_user ne lit plus les
    empreintes de jetons : migration 0010, DEC-046)."""
    async with owner_transaction() as s:
        await s.execute(text(sql), params)


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


# ---------------------------------------------------------------------------
# Parcours complet
# ---------------------------------------------------------------------------


async def test_parcours_complet(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    # --- US-01 : inscription ---
    email, token = await _inscrire(client, outbox, registre)
    assert outbox.nombre(email) == 1
    assert "token=" in outbox.sent[-1].html

    # Seul le hash SHA-256 du jeton est stocké, jamais la valeur brute.
    async with owner_transaction() as s:
        hashes = (
            await s.execute(
                text(
                    "SELECT j.token_hash, j.type_jeton, j.expire_le - j.created_at AS duree "
                    "FROM jeton_authentification j JOIN utilisateur u ON u.id = j.utilisateur_id "
                    "WHERE lower(u.email) = :e"
                ),
                {"e": email.lower()},
            )
        ).all()
    assert len(hashes) == 1
    assert hashes[0].token_hash == sha256_hex(token) != token
    assert hashes[0].type_jeton == "VERIFICATION_EMAIL"
    assert hashes[0].duree == timedelta(hours=24)

    # Connexion refusée tant que l'email n'est pas vérifié.
    assert (await _login(client, email)).status_code == 403

    # --- vérification email ---
    resp = await client.post("/auth/verify-email", json={"token": token})
    assert resp.status_code == 200

    # --- US-02 : connexion ---
    resp = await _login(client, email)
    assert resp.status_code == 200
    corps = resp.json()
    assert corps["token_type"] == "bearer"
    assert corps["expires_in"] == get_settings().JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert "refresh" not in resp.text.lower()  # le refresh n'est jamais dans le corps
    assert resp.headers["cache-control"] == "no-store"
    set_cookie = next(h for h in resp.headers.get_list("set-cookie") if REFRESH_COOKIE_NAME in h)
    attributs = {a.strip().lower() for a in set_cookie.split(";")[1:]}
    assert {"httponly", "samesite=lax", "path=/auth"} <= attributs
    # `Secure` suit REFRESH_COOKIE_SECURE (False par défaut en local HTTP).
    assert ("secure" in attributs) is get_settings().REFRESH_COOKIE_SECURE
    auth = {"Authorization": f"Bearer {corps['access_token']}"}

    # --- GET /me ---
    me = (await client.get("/me", headers=auth)).json()
    assert me["utilisateur"]["email"] == email
    assert me["utilisateur"]["role"] == "PROPRIETAIRE"
    assert me["utilisateur"]["email_verifie"] is True
    assert me["entreprise"]["statut_abonnement"] == "ACTIF"
    assert me["entreprise"]["profil_complet"] is False
    registre.entreprises.append(me["entreprise"]["id"])

    # --- US-04 / US-05 : profil entreprise, profil_complet calculé par PostgreSQL ---
    profil = _profil_complet()
    resp = await client.patch("/entreprise", json=profil, headers=auth)
    assert resp.status_code == 200, resp.text
    ent = resp.json()
    assert ent["profil_complet"] is True
    assert ent["siret"] == profil["siret"]
    assert ent["taux_tva_defaut"] == "20.00"
    assert ent["statut_abonnement"] == "ACTIF"

    # Un champ obligatoire vidé repasse profil_complet à false (colonne GENERATED).
    resp = await client.patch("/entreprise", json={"iban_rib": None}, headers=auth)
    assert resp.status_code == 200
    assert resp.json()["profil_complet"] is False
    assert resp.json()["nom_commercial"] == "Dupont Plomberie"  # mise à jour partielle

    # Corps vide : lecture sans modification.
    assert (await client.patch("/entreprise", json={}, headers=auth)).status_code == 200

    # --- US-42 : consentements ---
    liste = (await client.get("/consentements", headers=auth)).json()
    assert {(c["type_consentement"], c["version_document"]) for c in liste} == {
        ("CGU", CGU_VERSION),
        ("POLITIQUE_CONFIDENTIALITE", POLITIQUE_CONFIDENTIALITE_VERSION),
    }
    assert all(c["revoque_le"] is None for c in liste)

    resp = await client.post(
        "/consentements",
        json={"type_consentement": "TRAITEMENT_VOCAL_IA", "version_document": "2026-11"},
        headers={**auth, "User-Agent": "pytest-m1/1.0"},
    )
    assert resp.status_code == 201
    assert resp.json()["type_consentement"] == "TRAITEMENT_VOCAL_IA"
    assert len((await client.get("/consentements", headers=auth)).json()) == 3

    # ip_hash (HMAC-SHA256 hex 64) et user_agent sont conservés, l'IP brute jamais.
    async with owner_transaction() as s:
        lignes = (
            await s.execute(
                text(
                    "SELECT ip_hash, user_agent FROM consentement_utilisateur "
                    "WHERE utilisateur_id = :u"
                ),
                {"u": UUID(me["utilisateur"]["id"])},
            )
        ).all()
    assert len(lignes) == 3
    assert all(r.ip_hash and len(r.ip_hash) == 64 and "." not in r.ip_hash for r in lignes)
    assert {r.user_agent for r in lignes} == {"pytest-m1/1.0"}

    # --- US-02 : mot de passe oublié puis réinitialisation ---
    refresh_avant_reset = _refresh_cookie(await _login(client, email))
    resp = await client.post("/auth/forgot-password", json={"email": email})
    assert resp.status_code == 200
    assert outbox.nombre(email) == 2
    jeton_reset = outbox.dernier_jeton(email)

    resp = await client.post(
        "/auth/reset-password",
        json={"token": jeton_reset, "nouveau_mot_de_passe": NOUVEAU_MOT_DE_PASSE},
    )
    assert resp.status_code == 200
    assert (await _login(client, email, MOT_DE_PASSE)).status_code == 401
    assert (await _login(client, email, NOUVEAU_MOT_DE_PASSE)).status_code == 200
    # Le reset révoque les sessions existantes.
    resp = await client.post("/auth/refresh", headers=_cookie(refresh_avant_reset))
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Inscription : erreurs
# ---------------------------------------------------------------------------


async def test_register_email_deja_pris_insensible_a_la_casse(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    email, _ = await _inscrire(client, outbox, registre)
    resp = await client.post(
        "/auth/register",
        json={
            "email": email.upper(),
            "password": MOT_DE_PASSE,
            "accepte_cgu": True,
            "accepte_politique_confidentialite": True,
        },
    )
    assert resp.status_code == 409


@pytest.mark.parametrize(
    "corps",
    [
        {"accepte_cgu": False, "accepte_politique_confidentialite": True},
        {"accepte_cgu": True, "accepte_politique_confidentialite": False},
        {"accepte_cgu": True, "accepte_politique_confidentialite": True, "password": "court"},
        {"accepte_cgu": True, "accepte_politique_confidentialite": True, "email": "pas-un-email"},
        {"accepte_cgu": True, "accepte_politique_confidentialite": True, "role": "ADMIN"},
    ],
)
async def test_register_refuse_les_entrees_invalides(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    corps: dict[str, object],
) -> None:
    base = {"email": registre.nouvel_email(), "password": MOT_DE_PASSE}
    resp = await client.post("/auth/register", json={**base, **corps})
    assert resp.status_code == 422
    assert outbox.sent == []


# ---------------------------------------------------------------------------
# Connexion : erreurs
# ---------------------------------------------------------------------------


async def test_login_identifiants_invalides_indiscernables(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    mauvais_mdp = await _login(client, compte.email, "Mauvais-Mot-De-Passe-1")
    inconnu = await _login(client, registre.nouvel_email())
    assert mauvais_mdp.status_code == inconnu.status_code == 401
    assert mauvais_mdp.json() == inconnu.json()


async def test_login_email_non_verifie_refuse_403(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    email, _ = await _inscrire(client, outbox, registre)
    resp = await _login(client, email)
    assert resp.status_code == 403
    # Mauvais mot de passe sur compte non vérifié : 401, l'état du compte n'est pas divulgué.
    assert (await _login(client, email, "Mauvais-Mot-De-Passe-1")).status_code == 401


async def test_login_compte_cloture_refuse_403(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    await _sql_proprietaire(
        "UPDATE entreprise SET statut_abonnement = 'CLOTURE', cloture_le = now() WHERE id = :e",
        e=compte.entreprise_id,
    )
    assert (await _login(client, compte.email)).status_code == 403
    # Le refresh d'une session ouverte avant la clôture est lui aussi refusé.
    resp = await client.post("/auth/refresh", headers=_cookie(compte.refresh_token))
    assert resp.status_code == 401


async def test_compte_anonymise_ne_peut_plus_se_connecter(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    async with owner_transaction() as s:
        await s.execute(
            text("SELECT cloturer_et_anonymiser_compte(:e, NULL)"), {"e": compte.entreprise_id}
        )
    assert (await _login(client, compte.email)).status_code == 401
    resp = await client.post("/auth/refresh", headers=_cookie(compte.refresh_token))
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Jetons à usage unique : expirés, consommés, mauvais type
# ---------------------------------------------------------------------------


async def test_verify_email_jeton_expire(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    email, token = await _inscrire(client, outbox, registre)
    await _sql_proprietaire(
        "UPDATE jeton_authentification SET created_at = now() - interval '2 hours', "
        "expire_le = now() - interval '1 hour' "
        "WHERE utilisateur_id IN (SELECT id FROM utilisateur WHERE lower(email) = :e)",
        e=email.lower(),
    )
    assert (await client.post("/auth/verify-email", json={"token": token})).status_code == 400
    assert (await _login(client, email)).status_code == 403  # toujours non vérifié


async def test_verify_email_jeton_deja_consomme_ou_inconnu(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    _, token = await _inscrire(client, outbox, registre)
    assert (await client.post("/auth/verify-email", json={"token": token})).status_code == 200
    assert (await client.post("/auth/verify-email", json={"token": token})).status_code == 400
    resp = await client.post("/auth/verify-email", json={"token": "jeton-inconnu"})
    assert resp.status_code == 400


async def test_jeton_d_un_type_ne_sert_pas_pour_l_autre(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    email, token_verif = await _inscrire(client, outbox, registre)
    resp = await client.post(
        "/auth/reset-password",
        json={"token": token_verif, "nouveau_mot_de_passe": NOUVEAU_MOT_DE_PASSE},
    )
    assert resp.status_code == 400
    # Le jeton de vérification n'a pas été consommé par cette tentative.
    assert (await client.post("/auth/verify-email", json={"token": token_verif})).status_code == 200

    await client.post("/auth/forgot-password", json={"email": email})
    token_reset = outbox.dernier_jeton(email)
    assert (await client.post("/auth/verify-email", json={"token": token_reset})).status_code == 400


async def test_reset_password_jeton_expire_ou_deja_consomme(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    await client.post("/auth/forgot-password", json={"email": compte.email})
    token = outbox.dernier_jeton(compte.email)
    corps = {"token": token, "nouveau_mot_de_passe": NOUVEAU_MOT_DE_PASSE}
    assert (await client.post("/auth/reset-password", json=corps)).status_code == 200
    assert (await client.post("/auth/reset-password", json=corps)).status_code == 400

    await client.post("/auth/forgot-password", json={"email": compte.email})
    token2 = outbox.dernier_jeton(compte.email)
    await _sql_proprietaire(
        "UPDATE jeton_authentification SET created_at = now() - interval '3 hours', "
        "expire_le = now() - interval '2 hours' WHERE token_hash = :h",
        h=sha256_hex(token2),
    )
    resp = await client.post(
        "/auth/reset-password",
        json={"token": token2, "nouveau_mot_de_passe": "Autre-Mot-De-Passe-3"},
    )
    assert resp.status_code == 400


async def test_reset_password_trop_court_ne_consomme_pas_le_jeton(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    await client.post("/auth/forgot-password", json={"email": compte.email})
    token = outbox.dernier_jeton(compte.email)
    resp = await client.post(
        "/auth/reset-password", json={"token": token, "nouveau_mot_de_passe": "court"}
    )
    assert resp.status_code == 422
    resp = await client.post(
        "/auth/reset-password", json={"token": token, "nouveau_mot_de_passe": NOUVEAU_MOT_DE_PASSE}
    )
    assert resp.status_code == 200


async def test_forgot_password_reponse_neutre(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    inconnu = registre.nouvel_email()
    connu = await client.post("/auth/forgot-password", json={"email": compte.email})
    absent = await client.post("/auth/forgot-password", json={"email": inconnu})
    assert connu.status_code == absent.status_code == 200
    assert connu.json() == absent.json()
    assert outbox.nombre(compte.email) == 2  # vérification + réinitialisation
    assert outbox.nombre(inconnu) == 0


# ---------------------------------------------------------------------------
# Renvoi de l'email de vérification (E24 / D14, migration 0003, DEC-013)
# ---------------------------------------------------------------------------


async def _vieillir_jetons(email: str) -> None:
    """Recule la création des jetons du compte au-delà du délai minimal de renvoi (60 s)."""
    await _sql_proprietaire(
        "UPDATE jeton_authentification SET created_at = created_at - interval '2 minutes' "
        "WHERE utilisateur_id IN (SELECT id FROM utilisateur WHERE lower(email) = :e)",
        e=email.lower(),
    )


async def _renvoyer(client: AsyncClient, email: str) -> Response:
    return await client.post("/auth/resend-verification", json={"email": email})


async def test_renvoi_verification_invalide_l_ancien_lien(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    email, ancien = await _inscrire(client, outbox, registre)
    await _vieillir_jetons(email)

    resp = await _renvoyer(client, email)
    assert resp.status_code == 200
    assert outbox.nombre(email) == 2
    nouveau = outbox.dernier_jeton(email)
    assert nouveau != ancien

    # L'ancien lien est désactivé dès l'émission du suivant ; le nouveau fonctionne.
    assert (await client.post("/auth/verify-email", json={"token": ancien})).status_code == 400
    assert (await client.post("/auth/verify-email", json={"token": nouveau})).status_code == 200
    assert (await _login(client, email)).status_code == 200


async def test_renvoi_verification_respecte_le_delai_minimal(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    email, premier = await _inscrire(client, outbox, registre)
    # Moins de 60 s après l'inscription : aucun nouveau jeton, aucun email.
    assert (await _renvoyer(client, email)).status_code == 200
    assert outbox.nombre(email) == 1
    # Le premier lien reste valable tant qu'aucun renvoi n'a abouti.
    await _vieillir_jetons(email)
    assert (await _renvoyer(client, email)).status_code == 200
    assert outbox.nombre(email) == 2
    # Nouveau renvoi immédiat : de nouveau refusé silencieusement.
    assert (await _renvoyer(client, email)).status_code == 200
    assert outbox.nombre(email) == 2
    assert (await client.post("/auth/verify-email", json={"token": premier})).status_code == 400


async def test_renvoi_verification_reponse_identique_dans_tous_les_cas(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    inconnu = registre.nouvel_email()
    verifie = (await _compte_verifie(client, outbox, registre)).email
    cloture, _ = await _inscrire(client, outbox, registre)
    await _vieillir_jetons(cloture)
    await _sql_proprietaire(
        "UPDATE entreprise SET statut_abonnement = 'CLOTURE', cloture_le = now() "
        "WHERE id IN (SELECT entreprise_id FROM utilisateur WHERE lower(email) = :e)",
        e=cloture.lower(),
    )
    trop_tot, _ = await _inscrire(client, outbox, registre)
    normal, _ = await _inscrire(client, outbox, registre)
    await _vieillir_jetons(normal)

    avant = {e: outbox.nombre(e) for e in (inconnu, verifie, cloture, trop_tot, normal)}
    reponses = {e: await _renvoyer(client, e) for e in avant}

    # Code HTTP et corps strictement identiques : aucun cas n'est distinguable.
    attendu = (reponses[normal].status_code, reponses[normal].content)
    assert attendu[0] == 200
    for email, resp in reponses.items():
        assert (resp.status_code, resp.content) == attendu, email
    # Seul le cas normal déclenche un email.
    assert outbox.nombre(normal) == avant[normal] + 1
    for email in (inconnu, verifie, cloture, trop_tot):
        assert outbox.nombre(email) == avant[email], email


# ---------------------------------------------------------------------------
# Sessions : refresh (rotation), logout, JWT invalides
# ---------------------------------------------------------------------------


async def test_refresh_rotation_et_detection_de_rejeu(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)

    resp = await client.post("/auth/refresh", headers=_cookie(compte.refresh_token))
    assert resp.status_code == 200
    nouveau_refresh = _refresh_cookie(resp)
    assert nouveau_refresh != compte.refresh_token
    nouvel_access = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    assert (await client.get("/me", headers=nouvel_access)).status_code == 200

    # Rejeu de l'ancien refresh token : refusé ET toute la famille de sessions est révoquée.
    resp = await client.post("/auth/refresh", headers=_cookie(compte.refresh_token))
    assert resp.status_code == 401
    resp = await client.post("/auth/refresh", headers=_cookie(nouveau_refresh))
    assert resp.status_code == 401


async def test_refresh_sans_cookie_ou_inconnu(client: AsyncClient) -> None:
    assert (await client.post("/auth/refresh")).status_code == 401
    assert (await client.post("/auth/refresh", headers=_cookie("inconnu"))).status_code == 401


async def test_logout_revoque_la_session_et_est_idempotent(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    resp = await client.post("/auth/logout", headers=_cookie(compte.refresh_token))
    assert resp.status_code == 204
    assert (
        await client.post("/auth/refresh", headers=_cookie(compte.refresh_token))
    ).status_code == 401
    # Idempotent : sans cookie ou avec un jeton inconnu, toujours 204.
    assert (await client.post("/auth/logout")).status_code == 204
    assert (await client.post("/auth/logout", headers=_cookie("inconnu"))).status_code == 204


def _jwt(payload: dict[str, Any], key: str | None, alg: str = "HS256") -> str:
    return jwt.encode(payload, key, algorithm=alg)


def _payload(**surcharges: object) -> dict[str, Any]:
    maintenant = datetime.now(UTC)
    base = {
        "sub": str(uuid4()),
        "eid": str(uuid4()),
        "role": "PROPRIETAIRE",
        "typ": "access",
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=5),
    }
    return {**base, **surcharges}


@pytest.mark.parametrize("route", ["/me", "/consentements"])
async def test_routes_authentifiees_refusent_les_jwt_invalides(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes, route: str
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    passe = datetime.now(UTC) - timedelta(hours=1)
    jetons = {
        "absent": None,
        "garbage": "pas.un.jwt",
        "expire": create_access_token(
            compte.utilisateur_id, compte.entreprise_id, "PROPRIETAIRE", now=passe
        )[0],
        "autre_cle": _jwt(
            _payload(sub=str(compte.utilisateur_id), eid=str(compte.entreprise_id)),
            "une-autre-cle-secrete-de-plus-de-32-octets!!",
        ),
        "alg_none": _jwt(
            _payload(sub=str(compte.utilisateur_id), eid=str(compte.entreprise_id)), None, "none"
        ),
        "refresh_en_bearer": compte.refresh_token,
    }
    for nom, jeton in jetons.items():
        headers = {"Authorization": f"Bearer {jeton}"} if jeton else {}
        resp = await client.get(route, headers=headers)
        assert resp.status_code == 401, nom
        assert resp.headers["www-authenticate"] == "Bearer", nom


async def test_jwt_signe_mais_sans_claim_requis_ou_mauvais_type_refuse(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    secret = get_settings().JWT_SECRET_KEY
    assert secret is not None, "JWT_SECRET_KEY requis pour ce test"
    cle = secret.get_secret_value()
    base = {"sub": str(compte.utilisateur_id), "eid": str(compte.entreprise_id)}
    sans_eid = {k: v for k, v in _payload(**base).items() if k != "eid"}
    for payload in (_payload(**base, typ="refresh"), sans_eid):
        jeton = _jwt(payload, cle)
        resp = await client.get("/me", headers={"Authorization": f"Bearer {jeton}"})
        assert resp.status_code == 401


async def test_jwt_valide_d_un_compte_inexistant_refuse(client: AsyncClient) -> None:
    jeton, _ = create_access_token(uuid4(), uuid4(), "PROPRIETAIRE")
    resp = await client.get("/me", headers={"Authorization": f"Bearer {jeton}"})
    assert resp.status_code == 401  # fail-closed : aucune ligne visible sous RLS


# ---------------------------------------------------------------------------
# Protections de colonnes (US-04/05) et droits SQL
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "corps",
    [
        {"statut_abonnement": "SUSPENDU"},
        {"cloture_le": "2026-01-01T00:00:00Z"},
        {"profil_complet": True},
        {"id": str(uuid4())},
        {"logo_url": "http://169.254.169.254/latest"},
        {"siret": "123"},
        {"regime_tva": "AUTRE"},
        {"taux_tva_defaut": "120"},
        {"soumis_decennale": None},
    ],
)
async def test_patch_entreprise_refuse_les_champs_interdits_ou_invalides(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    corps: dict[str, object],
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    resp = await client.patch("/entreprise", json=corps, headers=compte.auth)
    assert resp.status_code == 422
    me = (await client.get("/me", headers=compte.auth)).json()
    assert me["entreprise"]["statut_abonnement"] == "ACTIF"


async def test_patch_entreprise_regles_metier_postgres(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    # Franchise en base : pas de TVA (ck_entreprise_franchise).
    resp = await client.patch(
        "/entreprise",
        json={"regime_tva": "FRANCHISE_BASE", "taux_tva_defaut": "20"},
        headers=compte.auth,
    )
    assert resp.status_code == 422

    resp = await client.patch(
        "/entreprise",
        json={"regime_tva": "FRANCHISE_BASE", "taux_tva_defaut": "0"},
        headers=compte.auth,
    )
    assert resp.status_code == 200
    assert resp.json()["regime_tva"] == "FRANCHISE_BASE"

    # Unicité du SIRET entre entreprises.
    siret = _siret()
    assert (
        await client.patch("/entreprise", json={"siret": siret}, headers=compte.auth)
    ).status_code == 200
    autre = await _compte_verifie(client, outbox, registre)
    resp = await client.patch("/entreprise", json={"siret": siret}, headers=autre.auth)
    assert resp.status_code == 409


async def test_patch_entreprise_reserve_au_proprietaire(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    await _sql_proprietaire(
        "UPDATE utilisateur SET role = 'COLLABORATEUR' WHERE id = :u", u=compte.utilisateur_id
    )
    resp = await _login(client, compte.email)
    auth = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    resp = await client.patch("/entreprise", json={"nom_commercial": "Pirate"}, headers=auth)
    assert resp.status_code == 403
    assert (await client.get("/me", headers=auth)).status_code == 200  # lecture permise


async def test_app_user_ne_peut_pas_modifier_les_colonnes_protegees_en_sql(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    interdits = (
        "UPDATE entreprise SET statut_abonnement = 'SUSPENDU'",
        "UPDATE entreprise SET cloture_le = now()",
        "UPDATE utilisateur SET email_verifie = true",
        "UPDATE utilisateur SET role = 'COLLABORATEUR'",
        "SELECT 1 FROM jeton_authentification",
        "SELECT 1 FROM session_auth",
        "INSERT INTO session_auth (entreprise_id, utilisateur_id, token_hash, expire_le) "
        "VALUES (gen_random_uuid(), gen_random_uuid(), repeat('a', 64), now() + interval '1 day')",
    )
    for sql in interdits:
        with pytest.raises(DBAPIError) as exc:
            async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
                await s.execute(text(sql))
        assert _sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE, sql


async def test_auth_user_n_a_aucun_acces_direct_aux_tables(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    await _compte_verifie(client, outbox, registre)
    for table in (
        "entreprise",
        "utilisateur",
        "jeton_authentification",
        "session_auth",
        "consentement_utilisateur",
    ):
        with pytest.raises(DBAPIError) as exc:
            async with get_sessionmaker(DbRole.AUTH)() as s, s.begin():
                await s.execute(text(f"SELECT 1 FROM {table}"))
        assert _sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE, table


async def test_consentements_sont_immuables_en_base(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    with pytest.raises(DBAPIError):
        async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
            await s.execute(text("DELETE FROM consentement_utilisateur"))
    # Seule la révocation est possible (trigger trg_consentement_garde) : pas de modification.
    with pytest.raises(DBAPIError):
        async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
            await s.execute(text("UPDATE consentement_utilisateur SET version_document = 'x'"))


async def test_consentement_invalide_refuse(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    for corps in (
        {"type_consentement": "MARKETING", "version_document": "1"},
        {"type_consentement": "CGU", "version_document": ""},
        {"type_consentement": "CGU"},
        {"type_consentement": "CGU", "version_document": "1", "utilisateur_id": str(uuid4())},
    ):
        resp = await client.post("/consentements", json=corps, headers=compte.auth)
        assert resp.status_code == 422, corps


# ---------------------------------------------------------------------------
# Isolation multi-tenant (RG_06) entre deux entreprises
# ---------------------------------------------------------------------------


async def test_isolation_rls_entre_deux_entreprises(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)
    assert a.entreprise_id != b.entreprise_id

    # --- /entreprise et /me : chacun ne voit et ne modifie que sa propre entreprise ---
    await client.patch("/entreprise", json={"nom_commercial": "Entreprise A"}, headers=a.auth)
    await client.patch("/entreprise", json={"nom_commercial": "Entreprise B"}, headers=b.auth)
    me_a = (await client.get("/me", headers=a.auth)).json()
    me_b = (await client.get("/me", headers=b.auth)).json()
    assert me_a["entreprise"]["id"] == str(a.entreprise_id)
    assert me_b["entreprise"]["id"] == str(b.entreprise_id)
    assert me_a["entreprise"]["nom_commercial"] == "Entreprise A"
    assert me_b["entreprise"]["nom_commercial"] == "Entreprise B"
    assert me_a["utilisateur"]["email"] == a.email and me_b["utilisateur"]["email"] == b.email

    # --- /consentements : listes disjointes ---
    await client.post(
        "/consentements",
        json={"type_consentement": "TRAITEMENT_VOCAL_IA", "version_document": "2026-11"},
        headers=a.auth,
    )
    liste_a = (await client.get("/consentements", headers=a.auth)).json()
    liste_b = (await client.get("/consentements", headers=b.auth)).json()
    assert len(liste_a) == 3 and len(liste_b) == 2
    assert {c["id"] for c in liste_a}.isdisjoint({c["id"] for c in liste_b})

    # --- SQL direct sous le contexte tenant de A ---
    with pytest.raises(DBAPIError) as exc:
        async with tenant_transaction(a.entreprise_id, a.utilisateur_id) as s:
            # Usurpation : insérer un consentement au nom de l'entreprise B (WITH CHECK).
            await s.execute(
                text(
                    "INSERT INTO consentement_utilisateur "
                    "(entreprise_id, utilisateur_id, type_consentement, version_document) "
                    "VALUES (:e, :u, 'CGU', 'usurpation')"
                ),
                {"e": b.entreprise_id, "u": b.utilisateur_id},
            )
    assert _sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE

    async with tenant_transaction(a.entreprise_id, a.utilisateur_id) as s:
        lues = (
            await s.execute(
                text("SELECT count(*) FROM entreprise WHERE id = :b"), {"b": b.entreprise_id}
            )
        ).scalar_one()
        maj = await s.execute(
            text("UPDATE entreprise SET nom_commercial = 'Piratée' WHERE id = :b"),
            {"b": b.entreprise_id},
        )
        # AsyncSession.execute est typé Result ; un UPDATE renvoie un CursorResult (rowcount).
        assert isinstance(maj, CursorResult)
        modifiees = maj.rowcount
        utilisateurs_b = (
            await s.execute(
                text("SELECT count(*) FROM utilisateur WHERE id = :b"), {"b": b.utilisateur_id}
            )
        ).scalar_one()
    assert lues == 0 and modifiees == 0 and utilisateurs_b == 0

    # Suppression refusée par les droits SQL (DELETE révoqué à app_user), UUID connu ou non.
    id_consentement_b = UUID(liste_b[0]["id"])
    for table, cle in (
        ("consentement_utilisateur", id_consentement_b),
        ("entreprise", b.entreprise_id),
        ("utilisateur", b.utilisateur_id),
    ):
        with pytest.raises(DBAPIError) as exc:
            async with tenant_transaction(a.entreprise_id, a.utilisateur_id) as s:
                await s.execute(text(f"DELETE FROM {table} WHERE id = :id"), {"id": cle})
        assert _sqlstate(exc.value) == INSUFFICIENT_PRIVILEGE, table

    me_b = (await client.get("/me", headers=b.auth)).json()
    assert me_b["entreprise"]["nom_commercial"] == "Entreprise B"


async def test_sessions_isolees_entre_utilisateurs(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """Le logout de A ne touche pas la session de B ; le refresh de B reste valide."""
    a = await _compte_verifie(client, outbox, registre)
    b = await _compte_verifie(client, outbox, registre)
    assert (await client.post("/auth/logout", headers=_cookie(a.refresh_token))).status_code == 204
    assert (await client.post("/auth/refresh", headers=_cookie(b.refresh_token))).status_code == 200


# ---------------------------------------------------------------------------
# Emails
# ---------------------------------------------------------------------------


async def test_message_de_verification_est_multipart_et_porte_le_lien() -> None:
    settings = get_settings().model_copy(update={"MAIL_FROM_EMAIL": "no-reply@rudder.example.com"})
    message = build_message(verification_email("marc@example.com", "jeton+/="), settings)
    assert message["To"] == "marc@example.com"
    assert "no-reply@rudder.example.com" in message["From"]
    assert message.get_content_type() == "multipart/alternative"
    partie_texte = message.get_body(("plain",))
    assert partie_texte is not None
    texte = partie_texte.get_content()
    assert "token=jeton%2B%2F%3D" in texte  # jeton encodé dans l'URL
    assert "24 heures" in texte


def test_smtp_sender_est_l_implementation_par_defaut() -> None:
    from app.core.mail import get_email_sender

    assert isinstance(get_email_sender(), SmtpEmailSender)


@pytest.mark.parametrize("secure", [False, True])
def test_cookie_refresh_secure_pilote_par_la_configuration(
    monkeypatch: pytest.MonkeyPatch, secure: bool
) -> None:
    from starlette.responses import Response as StarletteResponse

    from app.modules.m1_auth.router_auth import _set_refresh_cookie

    monkeypatch.setattr(get_settings(), "REFRESH_COOKIE_SECURE", secure)
    resp = StarletteResponse()
    _set_refresh_cookie(resp, "jeton")
    attributs = {a.strip().lower() for a in resp.headers["set-cookie"].split(";")[1:]}
    assert {"httponly", "samesite=lax", "path=/auth"} <= attributs
    assert ("secure" in attributs) is secure
