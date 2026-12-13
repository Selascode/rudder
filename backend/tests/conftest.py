import os

# Secret de test pour le hachage d'IP : posé AVANT tout import applicatif (get_settings est
# mis en cache). Une variable d'environnement ou un .env réel garde la priorité.
os.environ.setdefault("IP_HASH_PEPPER", "pepper-de-test-ne-jamais-utiliser-en-prod")
# Liens publics des devis (m6) : empreinte HMAC et adresse de la PWA, valeurs de test fixes.
os.environ.setdefault("PUBLIC_LINK_TOKEN_PEPPER", "pepper-liens-de-test-ne-jamais-utiliser")
os.environ.setdefault("FRONTEND_URL", "http://app.rudder.test")
# Back-office M7 (DEC-046) : secret des jetons de l'équipe, distinct de JWT_SECRET_KEY.
os.environ.setdefault(
    "BACKOFFICE_JWT_SECRET", "secret-back-office-de-test-ne-jamais-utiliser-en-prod"
)

import random  # noqa: E402
from collections.abc import AsyncIterator, Iterable, Iterator  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from uuid import UUID, uuid4  # noqa: E402

import asyncpg  # noqa: E402
import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.core import storage  # noqa: E402
from app.core.config import MissingSettingError, get_settings  # noqa: E402
from app.core.database import dispose_engines  # noqa: E402
from app.core.mail import OutgoingEmail, get_email_sender  # noqa: E402
from app.main import app  # noqa: E402
from tests.outils_migrations import dsn_asyncpg  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
async def _dispose_engines_en_fin_de_session() -> AsyncIterator[None]:
    yield
    await dispose_engines()


@pytest.fixture
async def base_jetable() -> AsyncIterator[str]:
    """URL SQLAlchemy (rôle owner) d'une base vide, supprimée en fin de test.

    Les migrations y sont jouées sans jamais toucher la base de développement.
    """
    try:
        url_owner = get_settings().database_url("DATABASE_URL_OWNER")
    except MissingSettingError:
        pytest.skip("DATABASE_URL_OWNER absent : migrations non testables")

    nom = f"rudder_migrations_test_{uuid4().hex[:12]}"
    admin = await asyncpg.connect(dsn_asyncpg(url_owner))
    try:
        await admin.execute(f'CREATE DATABASE "{nom}"')
        try:
            yield make_url(url_owner).set(database=nom).render_as_string(hide_password=False)
        finally:
            await admin.execute(f'DROP DATABASE IF EXISTS "{nom}" WITH (FORCE)')
    finally:
        await admin.close()


@asynccontextmanager
async def owner_transaction() -> AsyncIterator[AsyncConnection]:
    """Transaction du rôle propriétaire (superuser en local, DEC-003), réservée aux tests :
    préparer ou inspecter des données que `backoffice_user` ne lit ni n'écrit plus
    (contenu métier, empreintes de secrets : migration 0010, DEC-046)."""
    engine = create_async_engine(
        get_settings().database_url("DATABASE_URL_OWNER"), poolclass=NullPool
    )
    try:
        async with engine.begin() as conn:
            yield conn
    finally:
        await engine.dispose()


@dataclass(frozen=True)
class DeuxEntreprises:
    entreprise_a: UUID
    client_a: UUID
    entreprise_b: UUID
    client_b: UUID


async def _supprimer_entreprises(*entreprise_ids: UUID) -> None:
    """Nettoyage idempotent (rôle propriétaire : `backoffice_user` n'écrit plus dans m4).

    Supprime d'abord les lignes m4 et m3 que les tests créent dans A ou B
    (chantier avant client : clé étrangère).
    """
    ids = [str(e) for e in entreprise_ids]
    async with owner_transaction() as s:
        for table in ("chantier", "client", "prestation_catalogue"):
            await s.execute(
                text(f"DELETE FROM {table} WHERE entreprise_id = ANY(CAST(:ids AS uuid[]))"),
                {"ids": ids},
            )
        await s.execute(
            text("DELETE FROM entreprise WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": ids}
        )


@pytest.fixture
async def deux_entreprises() -> AsyncIterator[DeuxEntreprises]:
    """Entreprises A et B avec un client chacune, créées sous le rôle propriétaire.

    Les UUID sont générés côté Python AVANT tout INSERT, et l'insertion comme le test
    sont dans un try/finally : le nettoyage s'exécute systématiquement, que l'échec
    survienne pendant la création des données ou pendant le test.
    """
    data = DeuxEntreprises(
        entreprise_a=uuid4(), client_a=uuid4(), entreprise_b=uuid4(), client_b=uuid4()
    )
    try:
        async with owner_transaction() as s:
            for ent, cli, nom in (
                (data.entreprise_a, data.client_a, "A"),
                (data.entreprise_b, data.client_b, "B"),
            ):
                await s.execute(
                    text("INSERT INTO entreprise (id, nom_commercial) VALUES (:id, :nom)"),
                    {"id": ent, "nom": f"Test RLS Entreprise {nom}"},
                )
                await s.execute(
                    text(
                        "INSERT INTO client (id, entreprise_id, nom_ou_raison_sociale, "
                        "type_client) VALUES (:id, :ent, :nom, 'PARTICULIER')"
                    ),
                    {"id": cli, "ent": ent, "nom": f"Client de {nom}"},
                )
        yield data
    finally:
        await _supprimer_entreprises(data.entreprise_a, data.entreprise_b)


# ---------------------------------------------------------------------------
# m1_auth : client HTTP, boîte d'envoi d'emails en mémoire, comptes de test
# ---------------------------------------------------------------------------

EMAIL_DOMAINE_TEST = "rudder-tests.example.com"


class OutboxEmailSender:
    """Remplace le SMTP : capture les emails (le jeton brut n'existe qu'ici, seul son hash
    est en base)."""

    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []

    async def send(self, email: OutgoingEmail) -> None:
        self.sent.append(email)

    def dernier_jeton(self, to: str) -> str:
        """Jeton brut du dernier email envoyé à ``to`` (paramètre ``token=`` du lien)."""
        for email in reversed(self.sent):
            if email.to.lower() == to.lower():
                marqueur = "token="
                debut = email.text.index(marqueur) + len(marqueur)
                # Jeton urlsafe : s'arrête au paramètre suivant (« &invitation=1 », US-47).
                return email.text[debut:].split()[0].split("&")[0]
        raise AssertionError(f"Aucun email envoyé à {to}")

    def nombre(self, to: str) -> int:
        return sum(1 for e in self.sent if e.to.lower() == to.lower())


@pytest.fixture
def outbox() -> Iterator[OutboxEmailSender]:
    box = OutboxEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: box
    yield box
    app.dependency_overrides.pop(get_email_sender, None)


def ip_aleatoire() -> str:
    """Adresse propre à chaque test : les essais de connexion (DEC-075) ne s'additionnent ni
    d'un test à l'autre, ni d'une exécution à l'autre."""
    return f"10.{random.randrange(256)}.{random.randrange(256)}.{random.randrange(1, 255)}"


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app, client=(ip_aleatoire(), 4242))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@dataclass
class RegistreComptes:
    """Emails et entreprises créés pendant un test, supprimés en fin de test."""

    emails: list[str] = field(default_factory=list)
    entreprises: list[str] = field(default_factory=list)

    def nouvel_email(self) -> str:
        email = f"m1-{uuid4().hex[:12]}@{EMAIL_DOMAINE_TEST}"
        self.emails.append(email)
        return email


async def _purger_comptes(emails: list[str], entreprises: list[str]) -> None:
    """Nettoyage via le rôle propriétaire (superuser en local, cf. DEC-003).

    `trg_consentement_garde` interdit tout DELETE de consentement, même pour
    backoffice_user : on désactive les triggers (`session_replication_role = replica`) le
    temps de la purge, ce qui n'est possible que pour un superuser local de test.
    """
    owner_url = get_settings().database_url("DATABASE_URL_OWNER")
    engine = create_async_engine(owner_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL session_replication_role = replica"))
            ids = (
                (
                    await conn.execute(
                        text(
                            "SELECT DISTINCT entreprise_id FROM utilisateur "
                            "WHERE lower(email) = ANY(CAST(:emails AS text[])) "
                            "UNION SELECT unnest(CAST(:ents AS uuid[]))"
                        ),
                        {"emails": [e.lower() for e in emails], "ents": entreprises},
                    )
                )
                .scalars()
                .all()
            )
            if not ids:
                return
            for table in (
                # V2 : facturation, paiements, signatures, relances, abonnements Stripe
                "reglement_facture",
                "facture_total_tva",
                "ligne_facture",
                "facture",
                "signature_devis",
                "signature_otp",
                "relance_devis",
                "facture_abonnement",
                "abonnement_stripe",
                # m5 (devis validés et journal d'audit compris : triggers désactivés ici),
                # puis m4 et m3 : chantier avant client (clé étrangère).
                "journal_audit",
                "envoi_devis",
                "lien_partage_devis",
                "devis_total_tva",
                "ligne_devis",
                "devis",
                "dossier_devis",
                "compteur_numerotation",
                # m2 (après les devis qui les citent), puis m4 et m3.
                "signalement_ia",
                "enregistrement_vocal",
                "saisie_ecrite",
                "demande_source",
                "chantier",
                "client",
                "alias_prestation",
                "prestation_catalogue",
                "session_auth",
                "jeton_authentification",
                "consentement_utilisateur",
                "journal_administration",
                "feedback_beta",
                "utilisateur",
            ):
                await conn.execute(
                    text(f"DELETE FROM {table} WHERE entreprise_id = ANY(CAST(:ids AS uuid[]))"),
                    {"ids": ids},
                )
            await conn.execute(
                text("DELETE FROM entreprise WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": ids}
            )
        purger_s3(ids)
    finally:
        await engine.dispose()


def purger_s3(entreprise_ids: Iterable[object]) -> None:
    """Objets S3 des entreprises de test : PDF (m6), logos (m1) et audios (m2)."""
    s3 = storage.get_s3_client()
    bucket = storage.nom_bucket()
    reglages = get_settings()
    for entreprise_id in entreprise_ids:
        for prefixe in (
            reglages.S3_PREFIX_PDFS,
            reglages.S3_PREFIX_MEDIAS,
            reglages.S3_PREFIX_AUDIOS,
        ):
            reponse = s3.list_objects_v2(Bucket=bucket, Prefix=f"{prefixe}{entreprise_id}/")
            for objet in reponse.get("Contents", []):
                if "Key" in objet:
                    s3.delete_object(Bucket=bucket, Key=objet["Key"])


@pytest.fixture
async def registre() -> AsyncIterator[RegistreComptes]:
    reg = RegistreComptes()
    try:
        yield reg
    finally:
        await _purger_comptes(reg.emails, reg.entreprises)
