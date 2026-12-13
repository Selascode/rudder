"""Socle : cloisonnement des rôles PostgreSQL (RG_06, DEC-001).

* aucun rôle applicatif ne contourne la RLS ni n'administre le schéma ;
* aucun rôle applicatif n'accède à ``alembic_version`` ;
* ``journal_administration`` (sans RLS, cf. DEC-009) est fermé à app_user et auth_user ;
* la configuration du conteneur API ne permet pas d'utiliser ``backoffice_user``.

Nécessite la base Docker locale migrée (`alembic upgrade head`).
"""

from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core import database
from app.core.config import DatabaseUrlVar, MissingSettingError, Settings
from app.core.database import DbRole, get_sessionmaker

INSUFFICIENT_PRIVILEGE = "42501"
ROLES_APPLICATIFS = (DbRole.APP, DbRole.AUTH, DbRole.BACKOFFICE)
COMPOSE_FILE = Path(__file__).resolve().parents[2] / "docker-compose.yml"


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


async def _executer_sous(role: DbRole, sql: str) -> None:
    async with get_sessionmaker(role)() as s, s.begin():
        await s.execute(text(sql))


# ---------------------------------------------------------------------------
# Attributs des rôles
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ROLES_APPLICATIFS)
async def test_role_sans_privilege_d_administration(role: DbRole) -> None:
    async with get_sessionmaker(role)() as s, s.begin():
        row = (
            await s.execute(
                text(
                    "SELECT current_user, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
        ).one()
    assert tuple(row) == (role.value, False, False, False, False)


@pytest.mark.parametrize("role", ROLES_APPLICATIFS)
async def test_role_ne_peut_pas_devenir_owner(role: DbRole) -> None:
    with pytest.raises(DBAPIError) as exc_info:
        await _executer_sous(role, "SET ROLE rudder_owner")
    assert _sqlstate(exc_info.value) == INSUFFICIENT_PRIVILEGE


# ---------------------------------------------------------------------------
# alembic_version et DDL
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ROLES_APPLICATIFS)
async def test_alembic_version_illisible(role: DbRole) -> None:
    with pytest.raises(DBAPIError) as exc_info:
        await _executer_sous(role, "SELECT version_num FROM alembic_version")
    assert _sqlstate(exc_info.value) == INSUFFICIENT_PRIVILEGE


DDL_INTERDITS = (
    "CREATE TABLE intrusion (id int)",
    "CREATE SCHEMA intrusion",
    "CREATE FUNCTION intrusion() RETURNS int LANGUAGE sql AS 'SELECT 1'",
    "ALTER TABLE client DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE client NO FORCE ROW LEVEL SECURITY",
    "DROP POLICY isolation_tenant ON client",
    "ALTER TABLE client ADD COLUMN intrusion int",
    "DROP TABLE client",
    "TRUNCATE client",
)


@pytest.mark.parametrize("ddl", DDL_INTERDITS)
@pytest.mark.parametrize("role", ROLES_APPLICATIFS)
async def test_ddl_interdit(role: DbRole, ddl: str) -> None:
    with pytest.raises(DBAPIError) as exc_info:
        await _executer_sous(role, ddl)
    assert _sqlstate(exc_info.value) == INSUFFICIENT_PRIVILEGE, ddl


# ---------------------------------------------------------------------------
# journal_administration : aucun droit pour app_user et auth_user (DEC-009)
# ---------------------------------------------------------------------------

PRIVILEGES_TABLE = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")


@pytest.mark.parametrize("role", (DbRole.APP, DbRole.AUTH))
async def test_journal_administration_aucun_droit(role: DbRole) -> None:
    async with get_sessionmaker(DbRole.BACKOFFICE)() as s, s.begin():
        for privilege in PRIVILEGES_TABLE:
            accorde = (
                await s.execute(
                    text("SELECT has_table_privilege(:r, 'journal_administration', :p)"),
                    {"r": role.value, "p": privilege},
                )
            ).scalar_one()
            assert accorde is False, f"{role} a {privilege} sur journal_administration"
        colonne = (
            await s.execute(
                text(
                    "SELECT has_any_column_privilege(:r, 'journal_administration', "
                    "'SELECT, INSERT, UPDATE, REFERENCES')"
                ),
                {"r": role.value},
            )
        ).scalar_one()
        assert colonne is False, f"{role} a un droit de colonne sur journal_administration"

    with pytest.raises(DBAPIError) as exc_info:
        await _executer_sous(role, "SELECT count(*) FROM journal_administration")
    assert _sqlstate(exc_info.value) == INSUFFICIENT_PRIVILEGE


# ---------------------------------------------------------------------------
# backoffice_user inutilisable depuis la configuration du conteneur API
# ---------------------------------------------------------------------------


def _service_api() -> dict[str, Any]:
    compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
    service: dict[str, Any] = compose["services"]["api"]
    return service


def test_compose_api_ne_recoit_que_app_et_auth() -> None:
    service = _service_api()
    assert "env_file" not in service, "le conteneur API ne doit pas charger le .env complet"
    environnement: dict[str, Any] = service.get("environment", {})
    # Les modules pourront ajouter des variables (JWT, SMTP...), jamais d'autre URL PostgreSQL.
    urls_db = {cle for cle in environnement if cle.startswith("DATABASE_URL")}
    assert urls_db == {"DATABASE_URL_APP", "DATABASE_URL_AUTH"}
    contenu = " ".join(f"{cle}={valeur}" for cle, valeur in environnement.items())
    for interdit in ("backoffice_user", "rudder_owner", "BACKOFFICE", "OWNER"):
        assert interdit not in contenu


# Variables du worker IA (DEC-039, DEC-044) : app_user, S3 et fournisseurs d'IA, rien d'autre.
_VARIABLES_WORKER = {
    "APP_ENV",
    "DATABASE_URL_APP",
    "FRONTEND_URL",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "MAIL_FROM_EMAIL",
    "MAIL_FROM_NAME",
    "WORKER_POLL_INTERVAL_SECONDS",
    "S3_ENDPOINT_URL",
    "S3_REGION",
    "S3_ACCESS_KEY",
    "S3_SECRET_KEY",
    "S3_BUCKET_NAME",
    "AI_PROVIDER",
    "AI_LLM_SORTIE",
    "AI_TIMEOUT_SECONDS",
    "AI_MAX_TENTATIVES",
    *(
        f"AI_{capacite}_{nom}"
        for capacite in ("STT", "LLM")
        for nom in ("PROVIDER", "MODEL", "BASE_URL", "API_KEY", "LOCALISATION")
    ),
}


def _compose() -> dict[str, Any]:
    compose: dict[str, Any] = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
    return compose


def test_compose_worker_ne_recoit_que_app_user() -> None:
    """Worker IA (m2, DEC-039) : app_user seul, ni auth_user ni rôle privilégié ; variables
    des fournisseurs d'IA seulement en plus (DEC-044)."""
    service: dict[str, Any] = _compose()["services"]["worker"]
    assert "env_file" not in service and "ports" not in service
    environnement: dict[str, Any] = service.get("environment", {})
    assert set(environnement) == _VARIABLES_WORKER
    contenu = " ".join(f"{cle}={valeur}" for cle, valeur in environnement.items())
    for interdit in ("auth_user", "backoffice_user", "rudder_owner", "JWT", "PEPPER"):
        assert interdit not in contenu
    # Clés des fournisseurs : lues depuis .env (jamais écrites dans le compose).
    for cle in ("AI_STT_API_KEY", "AI_LLM_API_KEY"):
        assert environnement[cle] == f"${{{cle}:-}}"


def test_compose_seul_le_worker_recoit_les_cles_ia() -> None:
    for nom, service in _compose()["services"].items():
        if nom != "worker":
            assert not any(cle.startswith("AI_") for cle in service.get("environment", {})), nom


def test_compose_ia_locale_optionnelle_et_fermee() -> None:
    """Profil « ia-local » (DEC-044) : jamais lancé par défaut, images figées. Ports : aucun pour
    Ollama ; whisper.cpp sur la boucle locale SEULEMENT, pour le worker hors Docker (DEC-048)."""
    services = _compose()["services"]
    for nom in ("ollama", "whisper"):
        service: dict[str, Any] = services[nom]
        assert service["profiles"] == ["ia-local"], nom
        assert "env_file" not in service, nom
        image: str = service["image"]
        assert "@sha256:" in image or image.rsplit(":", 1)[-1][0].isdigit(), image
    assert "ports" not in services["ollama"]
    ports: list[str] = services["whisper"]["ports"]
    assert ports and all(p.startswith("127.0.0.1:") and p.endswith(":8080") for p in ports), ports


def test_config_worker_sans_auth_user(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("DATABASE_URL_OWNER", "DATABASE_URL_BACKOFFICE", "DATABASE_URL_AUTH"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://app_user:x@db:5432/rudder")
    settings_worker = Settings(_env_file=None)
    with pytest.raises(MissingSettingError, match="DATABASE_URL_AUTH"):
        settings_worker.database_url("DATABASE_URL_AUTH")


def test_config_api_refuse_owner_et_backoffice(monkeypatch: pytest.MonkeyPatch) -> None:
    """Environnement identique à celui du conteneur API : seules les URL app et auth."""
    for var in ("DATABASE_URL_OWNER", "DATABASE_URL_BACKOFFICE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DATABASE_URL_APP", "postgresql+asyncpg://app_user:x@db:5432/rudder")
    monkeypatch.setenv("DATABASE_URL_AUTH", "postgresql+asyncpg://auth_user:x@db:5432/rudder")
    settings_api = Settings(_env_file=None)

    urls_interdites: tuple[DatabaseUrlVar, ...] = ("DATABASE_URL_OWNER", "DATABASE_URL_BACKOFFICE")
    for var in urls_interdites:
        with pytest.raises(MissingSettingError, match=var):
            settings_api.database_url(var)

    monkeypatch.setattr(database, "get_settings", lambda: settings_api)
    monkeypatch.setattr(database, "_engines", {})
    with pytest.raises(MissingSettingError, match="DATABASE_URL_BACKOFFICE"):
        database.get_engine(DbRole.BACKOFFICE)


# ---------------------------------------------------------------------------
# Back-office M7 (DEC-046) : conteneur séparé, backoffice_user seul
# ---------------------------------------------------------------------------

_VARIABLES_BACKOFFICE = {
    "APP_ENV",
    "APP_NAME",
    "FRONTEND_URL",
    "BACKOFFICE_CORS_ORIGINS",
    "FORWARDED_ALLOW_IPS",
    "DATABASE_URL_BACKOFFICE",
    "BACKOFFICE_JWT_SECRET",
    "BACKOFFICE_JWT_EXPIRE_MINUTES",
    "BACKOFFICE_TOTP_REQUIS",
    "PILOTE_ACTIVATION_HEURES",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "MAIL_FROM_EMAIL",
    "MAIL_FROM_NAME",
    "S3_ENDPOINT_URL",
    "S3_REGION",
    "S3_ACCESS_KEY",
    "S3_SECRET_KEY",
    "S3_BUCKET_NAME",
}


def test_compose_backoffice_isole() -> None:
    """Application distincte (`m7_backoffice.app`), profil dédié, backoffice_user seul, port
    local ; ni le secret des jetons d'artisan ni les URL des autres rôles."""
    service: dict[str, Any] = _compose()["services"]["backoffice"]
    assert "env_file" not in service
    assert service["profiles"] == ["backoffice"]
    assert "app.modules.m7_backoffice.app:app" in service["command"]
    assert all(str(p).startswith("127.0.0.1:") for p in service["ports"])
    environnement: dict[str, Any] = service["environment"]
    assert set(environnement) == _VARIABLES_BACKOFFICE
    assert environnement["DATABASE_URL_BACKOFFICE"].startswith(
        "postgresql+asyncpg://backoffice_user:"
    )
    contenu = " ".join(f"{cle}={valeur}" for cle, valeur in environnement.items())
    for interdit in ("app_user", "auth_user", "rudder_owner", "JWT_SECRET_KEY", "PEPPER"):
        assert interdit not in contenu


def test_compose_secret_back_office_reserve_au_back_office() -> None:
    for nom, service in _compose()["services"].items():
        if nom != "backoffice":
            environnement = service.get("environment", {})
            assert not any(cle.startswith("BACKOFFICE_") for cle in environnement), nom
