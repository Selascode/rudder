"""Purge RGPD des audios, transcriptions et saisies écrites (US-45, DEC-041).

Sous ``backoffice_user`` (rôle réservé à M7/M8). Un contenu est effacé dès que :

1. son échéance (`date_suppression_prevue`, 7 jours après la dictée) est passée ;
2. ou le devis qui en est issu est clos (validé, envoyé, accepté, refusé ou archivé) ;
3. ou la dictée a abouti (PRET) mais son brouillon a été supprimé.

Une dictée en ERREUR est gardée jusqu'à l'échéance : « Réessayer » reste possible 7 jours
(décision du porteur de projet). L'objet S3 est supprimé AVANT la mise à NULL en base : si
la base échoue ensuite, l'objet n'existe déjà plus et le passage suivant termine (la
suppression S3 est idempotente) ; si S3 échoue, rien n'est marqué effacé. Enfin, les objets
`audios/` qu'aucun enregistrement ne cite (dépôt dont la transaction a échoué, compte clôturé)
sont supprimés au-delà d'un délai de garde.

Le journal d'administration reçoit, par entreprise, des compteurs : jamais de contenu.
"""

import json
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import backoffice_transaction
from app.core.storage import StorageError, lister_objets, supprimer_objet
from app.modules.m2_ia import contrat as m2
from app.modules.m5_devis import contrat as m5

logger = logging.getLogger(__name__)

ACTION_JOURNAL = "PURGE_RGPD"


def a_effacer(contenu: m2.ContenuConserve, devis_clos: bool | None, maintenant: datetime) -> bool:
    """Règle US-45. `devis_clos` : None si la dictée n'a (plus) aucun devis."""
    if contenu.echeance <= maintenant:
        return True
    if devis_clos is not None:
        return devis_clos
    return contenu.statut == "PRET"  # brouillon issu de la dictée supprimé


@dataclass
class Bilan:
    """Compteurs d'une passe, par entreprise ; `echecs` : contenus laissés pour la suivante."""

    par_entreprise: defaultdict[UUID, Counter[str]] = field(
        default_factory=lambda: defaultdict(Counter)
    )
    echecs: int = 0

    def total(self, cle: str) -> int:
        return sum(c[cle] for c in self.par_entreprise.values())


async def _effacer_page(page: list[m2.ContenuConserve], maintenant: datetime, bilan: Bilan) -> None:
    async with backoffice_transaction() as s:
        clos = await m5.devis_clos_des_demandes(s, [c.demande_id for c in page])
        for contenu in page:
            if not a_effacer(contenu, clos.get(contenu.demande_id), maintenant):
                continue
            if contenu.cle_audio is not None:
                try:
                    await supprimer_objet(contenu.cle_audio)
                except StorageError:
                    logger.warning(
                        "Purge : audio de la demande %s non supprimé", contenu.demande_id
                    )
                    bilan.echecs += 1
                    continue
            efface = await m2.effacer_contenu(s, contenu)
            if efface == m2.Efface():
                continue  # déjà effacé par une purge concurrente : rien à compter
            compteurs = bilan.par_entreprise[contenu.entreprise_id]
            compteurs["audios"] += efface.audio
            compteurs["transcriptions"] += efface.transcription
            compteurs["saisies_ecrites"] += efface.saisie


async def purger_contenus(
    bilan: Bilan, *, maintenant: datetime, entreprise_id: UUID | None = None
) -> None:
    """Parcourt tous les contenus conservés, page par page (une transaction par page)."""
    lot = get_settings().PURGE_LOT
    apres: UUID | None = None
    while True:
        async with backoffice_transaction() as s:
            page = await m2.contenus_conserves(
                s, apres=apres, limite=lot, entreprise_id=entreprise_id
            )
        if not page:
            return
        await _effacer_page(page, maintenant, bilan)
        if len(page) < lot:
            return
        apres = page[-1].demande_id


def _entreprise_de_la_cle(cle: str, prefixe: str) -> UUID | None:
    """`audios/{entreprise_id}/{idempotency_key}.ext` -> entreprise_id."""
    try:
        return UUID(cle.removeprefix(prefixe).split("/", 1)[0])
    except ValueError:
        return None


async def purger_orphelins(
    bilan: Bilan, *, maintenant: datetime, entreprise_id: UUID | None = None
) -> None:
    """Supprime les objets `audios/` qu'aucun enregistrement ne cite, déposés depuis plus que
    le délai de garde (un dépôt en cours n'a pas encore sa ligne en base)."""
    reglages = get_settings()
    racine = reglages.S3_PREFIX_AUDIOS
    prefixe = f"{racine}{entreprise_id}/" if entreprise_id else racine
    limite = maintenant - timedelta(minutes=reglages.PURGE_DELAI_ORPHELINS_MINUTES)
    try:
        objets = [o for o in await lister_objets(prefixe) if o.modifie_le <= limite]
    except StorageError:
        logger.warning("Purge : liste des audios indisponible, orphelins reportés")
        bilan.echecs += 1
        return
    for debut in range(0, len(objets), reglages.PURGE_LOT):
        lot = objets[debut : debut + reglages.PURGE_LOT]
        async with backoffice_transaction() as s:
            citees = await m2.cles_audio_referencees(s, [o.cle for o in lot])
        for objet in lot:
            if objet.cle in citees:
                continue
            try:
                await supprimer_objet(objet.cle)
            except StorageError:
                bilan.echecs += 1
                continue
            ent = _entreprise_de_la_cle(objet.cle, racine)
            if ent is not None:
                bilan.par_entreprise[ent]["audios_orphelins"] += 1


async def _journaliser(bilan: Bilan) -> None:
    async with backoffice_transaction() as s:
        for ent, compteurs in bilan.par_entreprise.items():
            details = {cle: n for cle, n in compteurs.items() if n}
            await s.execute(
                text(
                    "INSERT INTO journal_administration "
                    "(entreprise_id, acteur_type, action, details) "
                    "VALUES (:ent, 'SYSTEME', :action, CAST(:details AS jsonb))"
                ),
                {"ent": ent, "action": ACTION_JOURNAL, "details": json.dumps(details)},
            )


async def passe(*, maintenant: datetime | None = None, entreprise_id: UUID | None = None) -> Bilan:
    """Une passe complète : contenus, orphelins, journal. `entreprise_id` : tests."""
    instant = maintenant or datetime.now(UTC)
    bilan = Bilan()
    await purger_contenus(bilan, maintenant=instant, entreprise_id=entreprise_id)
    await purger_orphelins(bilan, maintenant=instant, entreprise_id=entreprise_id)
    await _journaliser(bilan)
    logger.info(
        "Purge RGPD : %s audio(s), %s transcription(s), %s saisie(s), %s orphelin(s), %s échec(s)",
        bilan.total("audios"),
        bilan.total("transcriptions"),
        bilan.total("saisies_ecrites"),
        bilan.total("audios_orphelins"),
        bilan.echecs,
    )
    return bilan
