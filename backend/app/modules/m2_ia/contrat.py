"""Contrat de m2_ia pour la purge RGPD de m8_jobs (US-45, DEC-041) et les comptages du
back-office m7 (US-48, DEC-046 : nombres et dates seulement, jamais de contenu).

m8 n'écrit jamais dans les tables de m2 : il lit ici les contenus encore conservés et
demande leur effacement. Fonctions appelées dans une transaction ``backoffice_user``
(politique ``backoffice_access`` : toutes les entreprises).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m2_ia import documents as _docs

TypeSource = Literal["VOCAL", "ECRIT"]
DocumentFormatRefuse = _docs.DocumentFormatRefuse
DocumentIllisible = _docs.DocumentIllisible
DocumentTropLourd = _docs.DocumentTropLourd
ResultatAttestation = _docs.ResultatAttestation
ResultatRib = _docs.ResultatRib
PropositionPrestationPdf = _docs.PropositionPrestationPdf
SuggestionOubliIA = _docs.SuggestionOubliIA
TAILLE_MAX_DOCUMENT = _docs.TAILLE_MAX_DOCUMENT
analyser_attestation = _docs.analyser_attestation
analyser_rib = _docs.analyser_rib
analyser_catalogue_pdf = _docs.analyser_catalogue_pdf
suggerer_oublis_devis = _docs.suggerer_oublis_devis


@dataclass(frozen=True, slots=True)
class ContenuConserve:
    """Audio, transcription ou texte tapé pas encore effacé."""

    demande_id: UUID
    entreprise_id: UUID
    type_source: TypeSource
    statut: str
    echeance: datetime
    cle_audio: str | None
    texte_present: bool


@dataclass(frozen=True, slots=True)
class Efface:
    """Ce que l'effacement a réellement retiré (compteurs du journal, sans contenu)."""

    audio: bool = False
    transcription: bool = False
    saisie: bool = False


async def contenus_conserves(
    s: AsyncSession, *, apres: UUID | None, limite: int, entreprise_id: UUID | None = None
) -> list[ContenuConserve]:
    """Page suivante (par identifiant croissant) des contenus encore conservés.
    `entreprise_id` : restreint à une entreprise (tests sur la base partagée).

    Par `dictees_a_purger()` (migration 0010, DEC-046) : backoffice_user ne lit pas le texte
    des dictées, seulement s'il est encore présent."""
    lignes = await s.execute(
        text("SELECT * FROM dictees_a_purger(:apres, :limite, :ent)"),
        {"apres": apres, "limite": limite, "ent": entreprise_id},
    )
    return [
        ContenuConserve(
            demande_id=lg.demande_id,
            entreprise_id=lg.entreprise_id,
            type_source=lg.type_source,
            statut=lg.statut,
            echeance=lg.echeance,
            cle_audio=lg.cle_audio,
            texte_present=lg.texte_present,
        )
        for lg in lignes
    ]


async def effacer_contenu(s: AsyncSession, contenu: ContenuConserve) -> Efface:
    """Efface audio (référence), transcription ou texte tapé, par `effacer_dictee()`
    (migration 0010). Idempotent : un contenu déjà effacé (purge concurrente) ne compte pas.
    L'objet S3 est supprimé AVANT, par l'appelant."""
    ligne = (
        await s.execute(
            text("SELECT audio, transcription, saisie FROM effacer_dictee(:id)"),
            {"id": contenu.demande_id},
        )
    ).one()
    return Efface(audio=ligne.audio, transcription=ligne.transcription, saisie=ligne.saisie)


async def cles_audio_referencees(s: AsyncSession, cles: Sequence[str]) -> set[str]:
    """Parmi `cles`, celles encore citées par un enregistrement (non orphelines)."""
    if not cles:
        return set()
    lignes = await s.execute(
        text(
            "SELECT fichier_audio_url FROM enregistrement_vocal "
            "WHERE fichier_audio_url = ANY(CAST(:cles AS text[]))"
        ),
        {"cles": list(cles)},
    )
    return {lg.fichier_audio_url for lg in lignes}


@dataclass(frozen=True, slots=True)
class StatistiquesDictees:
    """Dictées d'une entreprise depuis une date ; `terminees` : prêtes ou en erreur."""

    vocales: int
    ecrites: int
    en_erreur: int
    terminees: int
    derniere_le: datetime | None


async def statistiques_dictees(
    s: AsyncSession, depuis: datetime
) -> dict[UUID, StatistiquesDictees]:
    lignes = await s.execute(
        text(
            "SELECT entreprise_id, "
            "count(*) FILTER (WHERE type_source = 'VOCAL' AND created_at >= :d) AS vocales, "
            "count(*) FILTER (WHERE type_source = 'ECRIT' AND created_at >= :d) AS ecrites, "
            "count(*) FILTER (WHERE statut = 'ERREUR' AND created_at >= :d) AS erreurs, "
            "count(*) FILTER (WHERE statut IN ('PRET', 'ERREUR') AND created_at >= :d) "
            "AS terminees, max(created_at) AS derniere "
            "FROM demande_source GROUP BY entreprise_id"
        ),
        {"d": depuis},
    )
    return {
        lg.entreprise_id: StatistiquesDictees(
            lg.vocales, lg.ecrites, lg.erreurs, lg.terminees, lg.derniere
        )
        for lg in lignes
    }


async def dates_des_dictees(s: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, datetime]:
    """Date de chaque dictée (délai dictée -> envoi du devis)."""
    if not ids:
        return {}
    lignes = await s.execute(
        text("SELECT id, created_at FROM demande_source WHERE id = ANY(CAST(:ids AS uuid[]))"),
        {"ids": [str(i) for i in ids]},
    )
    return {lg.id: lg.created_at for lg in lignes}


@dataclass(frozen=True, slots=True)
class SignalementEquipe:
    """Signalement d'erreur IA lisible par le back-office (US-12, migration 0012).
    Ne porte jamais la transcription, la saisie ni l'audio."""

    id: UUID
    entreprise_id: UUID
    demande_source_id: UUID
    objet: str
    commentaire: str | None
    created_at: datetime


async def lister_signalements(
    s: AsyncSession, *, entreprise_id: UUID | None = None, limite: int = 50
) -> list[SignalementEquipe]:
    """Signalements IA les plus récents, lus sous `backoffice_user` (US-12)."""
    clause = "WHERE entreprise_id = :eid " if entreprise_id is not None else ""
    params: dict[str, object] = {"limite": limite}
    if entreprise_id is not None:
        params["eid"] = entreprise_id
    lignes = await s.execute(
        text(
            "SELECT id, entreprise_id, demande_source_id, objet, commentaire, created_at "
            f"FROM signalement_ia {clause}"
            "ORDER BY created_at DESC, id DESC LIMIT :limite"
        ),
        params,
    )
    return [
        SignalementEquipe(
            id=lg.id,
            entreprise_id=lg.entreprise_id,
            demande_source_id=lg.demande_source_id,
            objet=lg.objet,
            commentaire=lg.commentaire,
            created_at=lg.created_at,
        )
        for lg in lignes
    ]
