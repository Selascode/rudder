"""Environnement Alembic — connexion EXCLUSIVE via DATABASE_URL_OWNER (rôle rudder_owner).

Aucun repli sur alembic.ini ni sur une autre URL : si DATABASE_URL_OWNER est absent,
la migration échoue explicitement.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from app.core.config import get_settings

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Schéma piloté par des migrations SQL explicites (source de vérité : le MPD).
target_metadata = None


def _owner_url() -> str:
    return get_settings().database_url("DATABASE_URL_OWNER")


def run_migrations_offline() -> None:
    """Génère le SQL sans connexion (``alembic upgrade head --sql``)."""
    context.configure(
        url=_owner_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(
        _owner_url(),
        poolclass=pool.NullPool,
        connect_args={"server_settings": {"application_name": "rudder-alembic"}},
    )
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_do_run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
