"""Outils partagés des tests de migrations Alembic (base jetable, exécution d'Alembic)."""

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
ALEMBIC_TIMEOUT_SECONDS = 120


def dsn_asyncpg(url_sqlalchemy: str, base: str | None = None) -> str:
    url = make_url(url_sqlalchemy).set(drivername="postgresql")
    if base is not None:
        url = url.set(database=base)
    return url.render_as_string(hide_password=False)


async def alembic(url_owner: str, *args: str) -> None:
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
