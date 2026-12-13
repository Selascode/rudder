"""Job périodique des relances automatiques de devis (US-37).

Réclame les relances dues via ``reclamer_relances_dues()`` sous ``app_user``, puis ouvre une
transaction cloisonnée (FORCE RLS) par entreprise et délègue l'envoi au contrat ``m6_documents``.
"""

import argparse
import asyncio
import logging
from uuid import UUID

from sqlalchemy import text

from app.core.database import DbRole, get_sessionmaker, tenant_transaction
from app.core.mail import EmailSender, get_email_sender
from app.modules.m6_documents import contrat as m6

logger = logging.getLogger(__name__)


async def executer_passe_relances(sender: EmailSender | None = None) -> int:
    """Exécute une passe de relances automatiques ; retourne le nombre d'envois réussis."""
    email_sender = sender or get_email_sender()
    async with get_sessionmaker(DbRole.APP)() as s, s.begin():
        dues = (
            await s.execute(
                text(
                    "SELECT entreprise_id, devis_id, numero_relance "
                    "FROM reclamer_relances_dues(50)"
                )
            )
        ).all()

    envoyees = 0
    for row in dues:
        eid = UUID(str(row.entreprise_id))
        did = UUID(str(row.devis_id))
        num = int(row.numero_relance)
        try:
            async with tenant_transaction(eid) as ts:
                if await m6.envoyer_relance_auto(ts, eid, did, num, email_sender):
                    envoyees += 1
        except Exception:
            logger.exception("Échec relance auto devis=%s", did)
    return envoyees


async def _main(*, une_fois: bool) -> None:
    if une_fois:
        nb = await executer_passe_relances()
        logger.info("Passe relances terminée : %d relance(s) envoyée(s)", nb)
        return
    while True:
        await executer_passe_relances()
        await asyncio.sleep(3600)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Job de relances automatiques des devis")
    parser.add_argument("--une-fois", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(_main(une_fois=args.une_fois))
