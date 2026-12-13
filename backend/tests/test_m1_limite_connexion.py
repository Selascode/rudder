"""Limite d'essais de connexion (DEC-075) : artisans (`/auth/login`) et équipe (`/admin/connexion`).

Sur 15 minutes glissantes : 5 échecs par compte depuis une même adresse, 20 par compte toutes
adresses confondues, 50 par adresse. Chaque test utilise ses propres adresses IP.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.database import DbRole, auth_transaction, get_sessionmaker
from app.main import app
from app.modules.m1_auth import tentatives
from app.modules.m7_backoffice import membres
from app.modules.m7_backoffice.app import app as app_backoffice
from tests.conftest import OutboxEmailSender, RegistreComptes, ip_aleatoire, owner_transaction
from tests.outils_migrations import alembic
from tests.test_m1_auth import (
    INSUFFICIENT_PRIVILEGE,
    NOUVEAU_MOT_DE_PASSE,
    _compte_verifie,
    _inscrire,
    _login,
)
from tests.test_m7_backoffice import MOT_DE_PASSE_EQUIPE, _code, _supprimer_membres

MAUVAIS = "Mauvais-Mot-De-Passe-1"


@asynccontextmanager
async def _depuis(ip: str, application: object = app) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=application, client=(ip, 4242))  # type: ignore[arg-type]
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _echouer(client: AsyncClient, email: str, fois: int) -> None:
    for _ in range(fois):
        assert (await _login(client, email, MAUVAIS)).status_code == 401


async def _inserer(email: str, ips: list[str], *, age: str = "1 minute") -> None:
    """Échecs déjà enregistrés, sans passer par Argon2 (seuils de 20 et de 50)."""
    async with owner_transaction() as s:
        for ip in ips:
            await s.execute(
                text(
                    "INSERT INTO tentative_connexion (compte_hash, ip_hash, created_at) "
                    "VALUES (:c, :i, now() - CAST(CAST(:age AS text) AS interval))"
                ),
                {
                    "c": tentatives.empreinte_compte(tentatives.ARTISAN, email),
                    "i": tentatives.empreinte_ip(tentatives.ARTISAN, ip),
                    "age": age,
                },
            )


async def _nb_essais(email: str) -> int:
    async with owner_transaction() as s:
        nb: int = (
            await s.execute(
                text("SELECT count(*) FROM tentative_connexion WHERE compte_hash = :c"),
                {"c": tentatives.empreinte_compte(tentatives.ARTISAN, email)},
            )
        ).scalar_one()
    return nb


async def _vieillir(email: str, duree: str) -> None:
    async with owner_transaction() as s:
        await s.execute(
            text(
                "UPDATE tentative_connexion SET created_at = created_at - "
                "CAST(CAST(:d AS text) AS interval) WHERE compte_hash = :c"
            ),
            {"d": duree, "c": tentatives.empreinte_compte(tentatives.ARTISAN, email)},
        )


def _verifier_refus(resp: Response) -> None:
    assert resp.status_code == 429, resp.text
    assert 1 <= int(resp.headers["Retry-After"]) <= 15 * 60
    assert resp.json()["detail"].startswith("Trop de tentatives de connexion. Réessayez dans ")


# --- Artisans ------------------------------------------------------------------


async def test_sixieme_essai_refuse_meme_avec_le_bon_mot_de_passe(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    await _echouer(client, compte.email, 5)
    _verifier_refus(await _login(client, compte.email, MAUVAIS))
    _verifier_refus(await _login(client, compte.email))
    # La casse de l'adresse ne donne pas de nouveaux essais.
    _verifier_refus(await _login(client, compte.email.upper()))
    # Un essai refusé n'est pas compté : le blocage ne se prolonge pas tout seul.
    assert await _nb_essais(compte.email) == 5


async def test_compte_inconnu_meme_reponse(client: AsyncClient, registre: RegistreComptes) -> None:
    inconnu = registre.nouvel_email()
    await _echouer(client, inconnu, 5)
    _verifier_refus(await _login(client, inconnu))


async def test_blocage_limite_a_l_adresse_fautive(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """Une seule adresse ne peut pas verrouiller le compte d'un artisan."""
    compte = await _compte_verifie(client, outbox, registre)
    await _echouer(client, compte.email, 5)
    for _ in range(20):
        assert (await _login(client, compte.email, MAUVAIS)).status_code == 429
    async with _depuis(ip_aleatoire()) as ailleurs:
        assert (await _login(ailleurs, compte.email)).status_code == 200


async def test_seuil_par_compte_toutes_adresses(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    await _inserer(compte.email, [ip_aleatoire() for _ in range(19)])
    await _echouer(client, compte.email, 1)
    async with _depuis(ip_aleatoire()) as ailleurs:
        _verifier_refus(await _login(ailleurs, compte.email))


async def test_seuil_par_adresse_tous_comptes(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    ip = ip_aleatoire()
    for _ in range(49):
        await _inserer(f"{uuid4().hex}@rudder-tests.example.com", [ip])
    async with _depuis(ip) as c:
        await _echouer(c, registre.nouvel_email(), 1)
        _verifier_refus(await _login(c, compte.email))
    assert (await _login(client, compte.email)).status_code == 200


async def test_connexion_reussie_remet_a_zero(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    for _ in range(2):
        await _echouer(client, compte.email, 4)
        assert (await _login(client, compte.email)).status_code == 200
    assert await _nb_essais(compte.email) == 0


async def test_bon_mot_de_passe_sur_compte_non_verifie_non_compte(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    email, _ = await _inscrire(client, outbox, registre)
    for _ in range(6):
        assert (await _login(client, email)).status_code == 403


async def test_reinitialisation_du_mot_de_passe_debloque(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    await _echouer(client, compte.email, 5)
    await client.post("/auth/forgot-password", json={"email": compte.email})
    resp = await client.post(
        "/auth/reset-password",
        json={
            "token": outbox.dernier_jeton(compte.email),
            "nouveau_mot_de_passe": NOUVEAU_MOT_DE_PASSE,
        },
    )
    assert resp.status_code == 200, resp.text
    assert (await _login(client, compte.email, NOUVEAU_MOT_DE_PASSE)).status_code == 200


async def test_deblocage_apres_quinze_minutes(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)
    await _echouer(client, compte.email, 5)
    await _vieillir(compte.email, "14 minutes")
    refus = await _login(client, compte.email)
    _verifier_refus(refus)
    assert int(refus.headers["Retry-After"]) <= 60
    assert refus.json()["detail"].endswith("Réessayez dans 1 minute.")
    await _vieillir(compte.email, "1 minute")
    assert (await _login(client, compte.email)).status_code == 200


async def test_essais_perimes_purges(client: AsyncClient, registre: RegistreComptes) -> None:
    """Aucune empreinte d'adresse IP ne reste au-delà de la fenêtre utile."""
    ancien = registre.nouvel_email()
    await _inserer(ancien, [ip_aleatoire()], age="16 minutes")
    await _echouer(client, registre.nouvel_email(), 1)
    assert await _nb_essais(ancien) == 0


async def test_rafale_simultanee_ne_depasse_pas_le_seuil(
    client: AsyncClient, registre: RegistreComptes
) -> None:
    email = registre.nouvel_email()
    codes = [
        r.status_code for r in await asyncio.gather(*(_login(client, email) for _ in range(12)))
    ]
    assert codes.count(401) == 5
    assert codes.count(429) == 7


def test_empreintes_cloisonnees_et_ipv6_par_reseau() -> None:
    ip = tentatives.empreinte_ip
    assert ip(tentatives.ARTISAN, None) is None
    # Un abonné IPv6 dispose d'un /64 entier : il compte pour une seule adresse.
    assert ip(tentatives.ARTISAN, "2001:db8:1:2::1") == ip(tentatives.ARTISAN, "2001:db8:1:2:f::9")
    assert ip(tentatives.ARTISAN, "2001:db8:1:2::1") != ip(tentatives.ARTISAN, "2001:db8:1:3::1")
    assert ip(tentatives.ARTISAN, "::ffff:192.0.2.1") == ip(tentatives.ARTISAN, "192.0.2.1")
    assert ip(tentatives.ARTISAN, "192.0.2.1") != ip(tentatives.ARTISAN, "192.0.2.2")
    compte = tentatives.empreinte_compte
    assert compte(tentatives.ARTISAN, " A@B.fr ") == compte(tentatives.ARTISAN, "a@b.fr")
    assert compte(tentatives.ARTISAN, "a@b.fr") != compte(tentatives.EQUIPE, "a@b.fr")


# --- Équipe (back-office) --------------------------------------------------------


@pytest.mark.parametrize("facteur", ["mot_de_passe", "code_totp"])
async def test_back_office_limite_les_deux_facteurs(
    facteur: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "BACKOFFICE_TOTP_REQUIS", True)
    email = f"equipe-{uuid4().hex[:10]}@rudder-tests.example.com"
    secret = await membres.creer(email, "Camille (équipe)", MOT_DE_PASSE_EQUIPE)
    async with owner_transaction() as s:
        membre_id = (
            await s.execute(text("SELECT id FROM membre_equipe WHERE email = :e"), {"e": email})
        ).scalar_one()
    bon = {"email": email, "mot_de_passe": MOT_DE_PASSE_EQUIPE, "code_totp": _code(secret)}
    faux = bon | (
        {"mot_de_passe": MAUVAIS} if facteur == "mot_de_passe" else {"code_totp": "000000"}
    )
    try:
        async with _depuis(ip_aleatoire(), app_backoffice) as bo:
            for _ in range(5):
                assert (await bo.post("/admin/connexion", json=faux)).status_code == 401
            _verifier_refus(await bo.post("/admin/connexion", json=bon))
        async with _depuis(ip_aleatoire(), app_backoffice) as bo:
            assert (await bo.post("/admin/connexion", json=bon)).status_code == 200
    finally:
        await _supprimer_membres(membre_id)


async def test_back_office_connexion_reussie_remet_a_zero() -> None:
    email = f"equipe-{uuid4().hex[:10]}@rudder-tests.example.com"
    secret = await membres.creer(email, "Camille (équipe)", MOT_DE_PASSE_EQUIPE)
    async with owner_transaction() as s:
        membre_id = (
            await s.execute(text("SELECT id FROM membre_equipe WHERE email = :e"), {"e": email})
        ).scalar_one()
    faux = {"email": email, "mot_de_passe": MAUVAIS, "code_totp": "000000"}
    try:
        async with _depuis(ip_aleatoire(), app_backoffice) as bo:
            for decalage in (0, 1):
                for _ in range(4):
                    assert (await bo.post("/admin/connexion", json=faux)).status_code == 401
                bon = faux | {
                    "mot_de_passe": MOT_DE_PASSE_EQUIPE,
                    "code_totp": _code(secret, decalage),
                }
                assert (await bo.post("/admin/connexion", json=bon)).status_code == 200
    finally:
        await _supprimer_membres(membre_id)


# --- Droits et migration ---------------------------------------------------------


@pytest.mark.parametrize("role", [DbRole.APP, DbRole.AUTH, DbRole.BACKOFFICE])
async def test_table_inaccessible_aux_roles_applicatifs(role: DbRole) -> None:
    for sql in (
        "SELECT 1 FROM tentative_connexion",
        "INSERT INTO tentative_connexion (compte_hash) VALUES (repeat('0', 64))",
        "DELETE FROM tentative_connexion",
    ):
        with pytest.raises(DBAPIError) as refus:
            async with get_sessionmaker(role)() as s, s.begin():
                await s.execute(text(sql))
        assert getattr(refus.value.orig, "sqlstate", None) == INSUFFICIENT_PRIVILEGE


async def test_app_user_ne_peut_ni_compter_ni_effacer() -> None:
    for appel in (
        "reserver_tentative_connexion(repeat('0', 64), NULL)",
        "effacer_tentatives_connexion(repeat('0', 64), NULL)",
        "effacer_tentatives_utilisateur(gen_random_uuid())",
    ):
        with pytest.raises(DBAPIError) as refus:
            async with get_sessionmaker(DbRole.APP)() as s, s.begin():
                await s.execute(text(f"SELECT {appel}"))
        assert getattr(refus.value.orig, "sqlstate", None) == INSUFFICIENT_PRIVILEGE


async def test_adresse_inconnue_limitee_par_compte() -> None:
    """Sans adresse client connue, le seuil de 5 par compte s'applique quand même."""
    email = f"{uuid4().hex}@rudder-tests.example.com"
    for _ in range(5):
        async with auth_transaction() as s:
            await tentatives.reserver(s, tentatives.ARTISAN, email, None)
    with pytest.raises(HTTPException) as refus:
        async with auth_transaction() as s:
            await tentatives.reserver(s, tentatives.ARTISAN, email, None)
    assert refus.value.status_code == 429


async def test_migration_0023_aller_retour(base_jetable: str) -> None:
    await alembic(base_jetable, "upgrade", "0023")
    await alembic(base_jetable, "downgrade", "0022")
    await alembic(base_jetable, "upgrade", "0023")
