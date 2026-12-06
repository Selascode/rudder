"""Worker IA (docs/03, séquence 2 de docs/04) : `python -m app.modules.m2_ia.worker`.

Pour chaque demande réclamée dans la file (`reclamer_demande()`, DEC-039) :
1. contexte de son entreprise (app_user + RLS) ; consentement revérifié (retrait possible
   entre l'envoi et le traitement, US-42) ;
2. vocal : audio relu dans S3, transcrit, transcription enregistrée -> EXTRACTION
   (vocabulaire d'amorce tiré du catalogue, DEC-049) ;
3. extraction structurée avec le catalogue SANS prix ; réponse validée (`Extraction`) ;
4. rapprochement déterministe avec le catalogue (m3) et, au nom exact, avec les clients
   (m4) ; brouillon A_VALIDER créé par m5, client, type et adresse cités enregistrés sur la
   demande et demande PRET, dans la même transaction. Prix : catalogue ou « À renseigner »
   (RG_02). Aucun client n'est créé par l'IA (US-15, RG_01). Remarques dictées : note
   interne du devis (m4), jamais imprimée.

Aucun appel à l'IA ne se fait transaction ouverte. Toute erreur passe la demande en ERREUR
avec un message pour l'artisan (bouton « Réessayer », US-09) ; les transitions sont gardées
par statut : un worker en retard ne réécrit jamais une demande reprise ou terminée.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal
from uuid import UUID

from pydantic import ValidationError

from app.core.config import get_settings
from app.core.database import dispose_engines, file_transaction, tenant_transaction
from app.core.mail import (
    EmailSender,
    get_email_sender,
    notification_dictee_erreur_email,
    notification_dictee_prete_email,
    send_safely,
)
from app.core.storage import StorageError, lire_objet
from app.modules.m1_auth import contrat as m1
from app.modules.m2_ia import audio
from app.modules.m2_ia import repository as repo
from app.modules.m2_ia.fournisseurs import (
    ConfigurationIAInvalide,
    FournisseurIndisponible,
    Fournisseurs,
    fournisseurs,
    vocabulaire_transcription,
)
from app.modules.m2_ia.schemas import Extraction, LigneExtraite
from app.modules.m3_catalogue import contrat as m3
from app.modules.m4_clients import contrat as m4
from app.modules.m5_devis import contrat as m5

logger = logging.getLogger(__name__)

EN_COURS = ("TRANSCRIPTION", "EXTRACTION")
_ERREUR_INTERNE = "Erreur inattendue pendant le traitement. Réessayez."
_CONSENTEMENT_RETIRE = "Traitement par l'IA non autorisé (consentement retiré)."
_AUDIO_ILLISIBLE = "L'enregistrement est illisible : dictez à nouveau."
_EXTRACTION_ILLISIBLE = "La réponse de l'IA est inexploitable. Réessayez."
_TEXTE_EFFACE = "Le texte a été effacé (conservation limitée) : saisissez-le à nouveau."
_AUCUNE_LIGNE = "Aucune prestation comprise : reformulez ou créez le devis à la main."


class EchecTraitement(Exception):
    """Échec attendu (message pour l'artisan) : la demande passe en ERREUR."""


@dataclass(frozen=True, slots=True)
class _Source:
    type_source: str
    texte: str | None  # transcription déjà faite, ou saisie écrite
    cle_audio: str | None


async def _source(entreprise_id: UUID, demande_id: UUID, utilisateur_id: UUID) -> _Source:
    async with tenant_transaction(entreprise_id) as s:
        if not await m1.consentement_ia_actif(s, utilisateur_id):
            raise EchecTraitement(_CONSENTEMENT_RETIRE)
        ligne = await repo.lire(s, demande_id)
    if ligne is None:
        raise EchecTraitement(_ERREUR_INTERNE)
    return _Source(ligne["type_source"], ligne["texte"], ligne["fichier_audio_url"])


async def _transcrire(
    f: Fournisseurs, entreprise_id: UUID, demande_id: UUID, source: _Source
) -> str | None:
    """Transcription (si pas déjà faite) puis passage en EXTRACTION. None : demande reprise
    ou terminée par un autre worker entre-temps."""
    texte = source.texte
    if texte is None:
        format_audio = audio.format_de_la_cle(source.cle_audio) if source.cle_audio else None
        if source.cle_audio is None or format_audio is None:
            raise EchecTraitement(_AUDIO_ILLISIBLE)
        try:
            contenu = await lire_objet(source.cle_audio)
        except StorageError:
            raise EchecTraitement("Enregistrement momentanément inaccessible. Réessayez.") from None
        async with tenant_transaction(entreprise_id) as s:
            vocabulaire = vocabulaire_transcription(await m3.contexte_extraction(s))
        texte = (
            await f.transcripteur.transcrire(contenu, format_audio.type_mime, vocabulaire)
        ).strip()
        if not texte:
            raise EchecTraitement("Aucune parole reconnue dans l'enregistrement.")
    async with tenant_transaction(entreprise_id) as s:
        if not await repo.changer_statut(s, demande_id, de=("TRANSCRIPTION",), vers="EXTRACTION"):
            return None
        if source.texte is None:
            await repo.enregistrer_transcription(s, demande_id, texte)
    return texte


def _ligne_brouillon(ligne: LigneExtraite, rapprochees: dict[str, UUID]) -> m5.LigneBrouillon:
    """Prestation rapprochée : tout vient du catalogue (prix compris). Sinon ligne libre
    « À renseigner » ; type ou unité devinés => faible confiance (US-13). Sans référence
    reconnue, la désignation est essayée telle quelle (un modèle local recopie souvent la
    désignation du catalogue sans remplir la référence) : rapprochement exact par m3."""
    reference = ligne.reference_catalogue
    prestation_id = (rapprochees.get(reference) if reference else None) or rapprochees.get(
        ligne.designation
    )
    if prestation_id is not None:
        return m5.LigneBrouillon(
            quantite=ligne.quantite,
            faible_confiance=ligne.faible_confiance,
            prestation_id=prestation_id,
        )
    return m5.LigneBrouillon(
        quantite=ligne.quantite,
        faible_confiance=ligne.faible_confiance or ligne.unite is None or ligne.type_ligne is None,
        designation=ligne.designation,
        type_ligne=ligne.type_ligne or "FOURNITURE",
        unite=ligne.unite or "UNITE",
    )


async def _extraire(
    f: Fournisseurs, entreprise_id: UUID, demande_id: UUID, type_source: str, texte: str
) -> UUID | None:
    """Extraction puis brouillon A_VALIDER et demande PRET (atomiques). Rend le devis, ou None
    si la demande a été reprise ou terminée par un autre worker."""
    async with tenant_transaction(entreprise_id) as s:
        catalogue = await m3.contexte_extraction(s)
    brut = await f.extracteur.extraire(texte, catalogue)
    try:
        extraction = Extraction.model_validate(brut)
    except ValidationError:
        raise EchecTraitement(_EXTRACTION_ILLISIBLE) from None
    if not extraction.lignes:
        raise EchecTraitement(_AUCUNE_LIGNE)

    mode_creation: Literal["VOCAL", "ECRIT"] = "VOCAL" if type_source == "VOCAL" else "ECRIT"
    async with tenant_transaction(entreprise_id) as s:
        # PRET posé en premier (verrou de la demande) ; annulé avec le brouillon en cas d'échec.
        if not await repo.changer_statut(s, demande_id, de=("EXTRACTION",), vers="PRET"):
            return None
        references = [
            terme
            for lg in extraction.lignes
            for terme in (lg.reference_catalogue, lg.designation)
            if terme
        ] + [
            terme
            for ob in extraction.oublis_possibles
            for terme in (ob.reference_catalogue, ob.designation)
            if terme
        ]
        rapprochees = await m3.rapprocher(s, references)
        client_id = await m4.client_au_nom(s, extraction.client) if extraction.client else None
        await repo.enregistrer_elements_cites(
            s,
            demande_id,
            client=extraction.client,
            type_client=extraction.type_client,
            adresse=extraction.adresse_chantier,
        )
        oublis_brouillon = [
            m5.OubliBrouillon(
                designation=ob.designation,
                motif=ob.motif,
                prestation_id=(
                    (rapprochees.get(ob.reference_catalogue) if ob.reference_catalogue else None)
                    or rapprochees.get(ob.designation)
                ),
                type_ligne=ob.type_ligne or "FORFAIT",
                unite=ob.unite or "FORFAIT",
            )
            for ob in extraction.oublis_possibles
        ]
        try:
            devis_id = await m5.creer_brouillon_ia(
                s,
                demande_source_id=demande_id,
                mode_creation=mode_creation,
                objet=extraction.objet or None,
                lignes=[_ligne_brouillon(lg, rapprochees) for lg in extraction.lignes],
                client_id=client_id,
                oublis_possibles=oublis_brouillon,
            )
        except m5.BrouillonImpossible as exc:
            raise EchecTraitement(str(exc)) from None
        if extraction.remarques:  # note interne du devis, jamais imprimée (DEC-050)
            await m4.ajouter_note_devis(s, devis_id, extraction.remarques)
        return devis_id


async def _marquer_erreur(entreprise_id: UUID, demande_id: UUID, message: str) -> bool:
    async with tenant_transaction(entreprise_id) as s:
        return await repo.changer_statut(
            s, demande_id, de=EN_COURS, vers="ERREUR", erreur_message=message, echec=True
        )


async def _notifier_par_email(
    sender: EmailSender | None,
    *,
    entreprise_id: UUID,
    utilisateur_id: UUID,
    demande_id: UUID,
    devis_id: UUID | None,
) -> None:
    """Notification neutre US-11 (hors transaction) : jamais de contenu métier ni de
    transcription. Un échec SMTP est journalisé par `send_safely`, jamais bloquant."""
    if sender is None:
        return
    try:
        async with tenant_transaction(entreprise_id) as s:
            dest = await m1.destinataire_notification(s, utilisateur_id)
    except Exception:
        logger.exception("Lecture du destinataire impossible pour la demande %s", demande_id)
        return
    if dest is None or not dest.notifications_email_actives:
        return
    email = (
        notification_dictee_prete_email(dest.email, dest.prenom, str(devis_id))
        if devis_id is not None
        else notification_dictee_erreur_email(dest.email, dest.prenom, str(demande_id))
    )
    await send_safely(sender, email)


async def traiter(
    f: Fournisseurs, demande: repo.DemandeReclamee, *, sender: EmailSender | None = None
) -> UUID | None:
    """Traite une demande réclamée ; rend le devis créé, sinon None (erreur ou reprise)."""
    eid, did, uid = demande.entreprise_id, demande.demande_id, demande.utilisateur_id
    try:
        source = await _source(eid, did, uid)
        texte = source.texte
        if demande.statut == "TRANSCRIPTION":
            texte = await _transcrire(f, eid, did, source)
            if texte is None:
                return None
        if texte is None:  # écrit purgé à l'échéance (M8, DEC-041) avant d'être traité
            raise EchecTraitement(
                _TEXTE_EFFACE if source.type_source == "ECRIT" else _AUDIO_ILLISIBLE
            )
        devis_id = await _extraire(f, eid, did, demande.type_source, texte)
        if devis_id is not None:
            await _notifier_par_email(
                sender, entreprise_id=eid, utilisateur_id=uid, demande_id=did, devis_id=devis_id
            )
        return devis_id
    except (EchecTraitement, FournisseurIndisponible) as exc:
        if await _marquer_erreur(eid, did, str(exc)):
            await _notifier_par_email(
                sender, entreprise_id=eid, utilisateur_id=uid, demande_id=did, devis_id=None
            )
    except Exception:
        logger.exception("Demande %s : échec inattendu du traitement", did)
        if await _marquer_erreur(eid, did, _ERREUR_INTERNE):
            await _notifier_par_email(
                sender, entreprise_id=eid, utilisateur_id=uid, demande_id=did, devis_id=None
            )
    return None


async def reclamer(entreprise_id: UUID | None = None) -> repo.DemandeReclamee | None:
    reglages = get_settings()
    async with file_transaction() as s:
        return await repo.reclamer(
            s,
            bail=timedelta(minutes=reglages.WORKER_BAIL_MINUTES),
            max_tentatives=reglages.WORKER_MAX_TENTATIVES,
            entreprise_id=entreprise_id,
        )


async def traiter_une_demande(
    f: Fournisseurs,
    *,
    entreprise_id: UUID | None = None,
    sender: EmailSender | None = None,
) -> repo.DemandeReclamee | None:
    """Réclame et traite la plus ancienne demande ; None si la file est vide.
    `entreprise_id` : file restreinte à une entreprise (tests sur la base partagée)."""
    demande = await reclamer(entreprise_id)
    if demande is not None and demande.statut in EN_COURS:
        await traiter(f, demande, sender=sender)
    return demande


async def boucle() -> None:
    f = fournisseurs()
    reglages = get_settings()
    pause = reglages.WORKER_POLL_INTERVAL_SECONDS
    sender = get_email_sender() if reglages.SMTP_HOST else None
    logger.info("Worker IA démarré (file interrogée toutes les %s s)", pause)
    try:
        while True:
            try:
                demande = await traiter_une_demande(f, sender=sender)
            except Exception:
                logger.exception("File IA indisponible")
                demande = None
            if demande is None:
                await asyncio.sleep(pause)
    finally:
        await dispose_engines()


def main() -> int:
    """Point d'entrée du conteneur. Configuration de l'IA invalide : arrêt immédiat (code 2)
    avec la liste des variables en cause, avant toute demande réclamée (DEC-044)."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        asyncio.run(boucle())
    except ConfigurationIAInvalide as exc:
        logger.error("Worker IA non démarré. %s", exc)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
