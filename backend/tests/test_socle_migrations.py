"""Socle : cycle complet des migrations Alembic sur une base JETABLE.

``upgrade head`` -> ``downgrade base`` -> ``upgrade head`` s'exécutent sur une base
créée puis supprimée par le test (jamais sur la base de développement). Les rôles
applicatifs sont des objets du cluster : ils existent déjà (init-roles.sh).

Nécessite DATABASE_URL_OWNER (rôle de migration) : test ignoré s'il est absent.
"""

import asyncio
import os
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

import asyncpg
import pytest
from sqlalchemy.engine import make_url

from app.core.config import MissingSettingError, get_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]
ALEMBIC_TIMEOUT_SECONDS = 120

# Empreinte du schéma : tables, RLS/FORCE, politiques, droits de table, fonctions.
_EMPREINTE_SQL = """
SELECT 'table:' || c.relname || ' rls=' || c.relrowsecurity || ' force=' || c.relforcerowsecurity
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'public' AND c.relkind = 'r'
UNION ALL
SELECT 'policy:' || tablename || '.' || policyname || ' ' || array_to_string(roles, ',')
  FROM pg_policies WHERE schemaname = 'public'
UNION ALL
SELECT 'grant:' || table_name || ' ' || grantee || ' ' || privilege_type
  FROM information_schema.role_table_grants
 WHERE table_schema = 'public' AND grantee IN ('app_user', 'auth_user', 'backoffice_user')
UNION ALL
SELECT 'function:' || p.oid::regprocedure::text
  FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
 WHERE n.nspname = 'public'
   AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
ORDER BY 1
"""


def _dsn_asyncpg(url_sqlalchemy: str, base: str | None = None) -> str:
    url = make_url(url_sqlalchemy).set(drivername="postgresql")
    if base is not None:
        url = url.set(database=base)
    return url.render_as_string(hide_password=False)


@pytest.fixture
async def base_jetable() -> AsyncIterator[str]:
    """URL SQLAlchemy (rôle owner) d'une base vide, supprimée en fin de test."""
    try:
        url_owner = get_settings().database_url("DATABASE_URL_OWNER")
    except MissingSettingError:
        pytest.skip("DATABASE_URL_OWNER absent : cycle des migrations non testable")

    nom = f"rudder_migrations_test_{uuid4().hex[:12]}"
    admin = await asyncpg.connect(_dsn_asyncpg(url_owner))
    try:
        await admin.execute(f'CREATE DATABASE "{nom}"')
        try:
            yield make_url(url_owner).set(database=nom).render_as_string(hide_password=False)
        finally:
            await admin.execute(f'DROP DATABASE IF EXISTS "{nom}" WITH (FORCE)')
    finally:
        await admin.close()


async def _alembic(url_owner: str, *args: str) -> None:
    env = {**os.environ, "DATABASE_URL_OWNER": url_owner}
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "alembic",
        *args,
        cwd=BACKEND_DIR,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    async with asyncio.timeout(ALEMBIC_TIMEOUT_SECONDS):
        sortie, _ = await proc.communicate()
    assert proc.returncode == 0, f"alembic {' '.join(args)} a échoué :\n{sortie.decode()}"


def _alembic_head() -> str:
    """Révision head d'après les scripts (sans connexion)."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    head = ScriptDirectory.from_config(Config(str(BACKEND_DIR / "alembic.ini"))).get_current_head()
    assert head is not None
    return head


async def _etat(url_owner: str) -> tuple[str | None, list[str]]:
    conn = await asyncpg.connect(_dsn_asyncpg(url_owner))
    try:
        existe = await conn.fetchval("SELECT to_regclass('public.alembic_version') IS NOT NULL")
        version = await conn.fetchval("SELECT version_num FROM alembic_version") if existe else None
        empreinte = [r[0] for r in await conn.fetch(_EMPREINTE_SQL)]
    finally:
        await conn.close()
    return version, empreinte


async def test_upgrade_downgrade_upgrade(base_jetable: str) -> None:
    head = _alembic_head()

    await _alembic(base_jetable, "upgrade", "head")
    version, empreinte_initiale = await _etat(base_jetable)
    assert version == head
    tables_force = [e for e in empreinte_initiale if e.endswith("rls=true force=true")]
    assert len(tables_force) >= 21, "FORCE RLS attendu sur toutes les tables tenant du MPD"
    assert not any(e.startswith("grant:alembic_version ") for e in empreinte_initiale)

    await _alembic(base_jetable, "downgrade", "base")
    version, empreinte_base = await _etat(base_jetable)
    assert version is None
    assert empreinte_base == ["table:alembic_version rls=false force=false"], (
        "downgrade base doit laisser un schéma vide (hors alembic_version et extensions)"
    )

    await _alembic(base_jetable, "upgrade", "head")
    version, empreinte_finale = await _etat(base_jetable)
    assert version == head
    assert empreinte_finale == empreinte_initiale
