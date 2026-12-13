"""Pile jetable des tests de bout en bout (DEC-077) : base `rudder_e2e` recréée, API, worker IA.

Lancée par Playwright (`cd frontend && npm run e2e`) ; seule, pour mettre au point un test :
    cd backend && uv run python -m scripts.pile_e2e

Les services du `docker-compose.yml` (db, minio, mailpit) doivent tourner. Ni la base ni le
bucket de développement ne sont touchés : le worker, en particulier, ne voit que `rudder_e2e`.
L'IA, les SMS, la PDP et Stripe sont simulés, quel que soit le `.env`.
"""

import asyncio
import os
import signal
import sys
from pathlib import Path

import asyncpg
from sqlalchemy.engine import make_url

from app.core.config import DatabaseUrlVar, get_settings
from app.core.storage import get_s3_client

BASE = "rudder_e2e"
BUCKET = "rudder-e2e"
PORT_API = "8010"
URL_PWA = "http://localhost:4174"
_HOTES_LOCAUX = {"localhost", "127.0.0.1", "::1"}
_ROLES: tuple[DatabaseUrlVar, ...] = (
    "DATABASE_URL_OWNER",
    "DATABASE_URL_APP",
    "DATABASE_URL_AUTH",
)
_BACKEND = Path(__file__).resolve().parents[1]


def _environnement() -> dict[str, str]:
    """Réglages de la pile, prioritaires sur le `.env`."""
    reglages = get_settings()
    urls: dict[str, str] = {}
    for variable in _ROLES:
        url = make_url(reglages.database_url(variable))
        if url.host not in _HOTES_LOCAUX:
            raise SystemExit(f"{variable} ne vise pas cette machine : base {BASE} non créée.")
        urls[variable] = url.set(database=BASE).render_as_string(hide_password=False)
    return {
        **urls,
        "APP_ENV": "development",
        "FRONTEND_URL": URL_PWA,
        "S3_BUCKET_NAME": BUCKET,
        "SMTP_HOST": "localhost",
        "SMTP_PORT": "1025",
        "AI_STT_PROVIDER": "simulateur",
        "AI_STT_LOCALISATION": "local",
        "AI_LLM_PROVIDER": "simulateur",
        "AI_LLM_LOCALISATION": "local",
        "SMS_PROVIDER": "simulateur",
        "PDP_PROVIDER": "simulateur",
        "STRIPE_MODE": "simulateur",
        "WORKER_POLL_INTERVAL_SECONDS": "1",
    }


async def _recreer_base(url_owner: str) -> None:
    # Connexion à la base de développement, le temps de recréer la base jetable.
    url = make_url(url_owner).set(drivername="postgresql")
    admin = await asyncpg.connect(url.render_as_string(hide_password=False))
    try:
        await admin.execute(f'DROP DATABASE IF EXISTS "{BASE}" WITH (FORCE)')
        await admin.execute(f'CREATE DATABASE "{BASE}"')
    finally:
        await admin.close()


def _vider_bucket() -> None:
    s3 = get_s3_client()
    if BUCKET not in {b.get("Name") for b in s3.list_buckets().get("Buckets", [])}:
        s3.create_bucket(Bucket=BUCKET)
        return
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET):
        for objet in page.get("Contents", []):
            s3.delete_object(Bucket=BUCKET, Key=objet["Key"])


async def _lancer(env: dict[str, str], *commande: str) -> asyncio.subprocess.Process:
    return await asyncio.create_subprocess_exec(
        sys.executable, "-m", *commande, cwd=_BACKEND, env=env
    )


async def main() -> int:
    url_owner = get_settings().database_url("DATABASE_URL_OWNER")
    env = {**os.environ, **_environnement()}
    await _recreer_base(url_owner)
    _vider_bucket()
    migrations = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "alembic", "upgrade", "head",
        cwd=_BACKEND, env=env, stderr=asyncio.subprocess.PIPE,
    )  # fmt: skip
    _, journal = await migrations.communicate()
    if migrations.returncode != 0:
        print(journal.decode(), file=sys.stderr)
        return 1

    # RG_06 : ni l'API ni le worker ne reçoivent le rôle propriétaire.
    del env["DATABASE_URL_OWNER"]
    arret = asyncio.Event()
    for recu in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(recu, arret.set)
    processus = [
        await _lancer(env, "uvicorn", "app.main:app", "--port", PORT_API, "--log-level", "warning"),
        await _lancer(env, "app.modules.m2_ia.worker"),
    ]
    attentes = [asyncio.create_task(p.wait()) for p in processus]
    demande_arret = asyncio.create_task(arret.wait())
    await asyncio.wait([*attentes, demande_arret], return_when=asyncio.FIRST_COMPLETED)
    for p in processus:
        if p.returncode is None:
            p.terminate()
    await asyncio.gather(*attentes)
    return 0 if arret.is_set() else 1  # un processus tombé tout seul est un échec


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
