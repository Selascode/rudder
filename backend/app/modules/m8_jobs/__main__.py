"""Job de purge RGPD (US-45, DEC-041) : `python -m app.modules.m8_jobs [--une-fois]`.

Sans option : une passe toutes les `PURGE_INTERVAL_MINUTES` (conteneur `purge`, profil
`jobs`). `--une-fois` : une seule passe, pour un ordonnanceur externe (cron, job Scaleway).
Seule `DATABASE_URL_BACKOFFICE` est requise côté base, avec l'accès S3.
"""

import argparse
import asyncio
import logging

from app.core.config import get_settings
from app.core.database import dispose_engines
from app.modules.m8_jobs.purge import passe

logger = logging.getLogger("app.modules.m8_jobs")


async def _executer(une_fois: bool) -> None:
    pause = get_settings().PURGE_INTERVAL_MINUTES * 60
    try:
        while True:
            try:
                await passe()
            except Exception:
                if une_fois:
                    raise
                logger.exception("Purge RGPD interrompue : nouvelle tentative au prochain passage")
            if une_fois:
                return
            await asyncio.sleep(pause)
    finally:
        await dispose_engines()


def main() -> None:
    parser = argparse.ArgumentParser(description="Purge RGPD des dictées (US-45).")
    parser.add_argument("--une-fois", action="store_true", help="une seule passe, puis arrêt")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(_executer(args.une_fois))


if __name__ == "__main__":
    main()
