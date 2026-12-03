"""Contrat de m2_ia pour la purge RGPD de m8_jobs (US-45, DEC-041).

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

TypeSource = Literal["VOCAL", "ECRIT"]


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


_CONSERVES = """
SELECT d.id, d.entreprise_id, d.type_source, d.statut, c.echeance, c.cle_audio, c.texte_present
  FROM (
        SELECT v.id, v.date_suppression_prevue AS echeance, v.fichier_audio_url AS cle_audio,
               v.transcription_texte IS NOT NULL AS texte_present
          FROM enregistrement_vocal v
         WHERE v.fichier_audio_url IS NOT NULL OR v.transcription_texte IS NOT NULL
        UNION ALL
        SELECT e.id, e.date_suppression_prevue, NULL, true
          FROM saisie_ecrite e
         WHERE e.texte_saisi IS NOT NULL
       ) c
  JOIN demande_source d ON d.id = c.id
 WHERE (CAST(:apres AS uuid) IS NULL OR d.id > CAST(:apres AS uuid))
   AND (CAST(:ent AS uuid) IS NULL OR d.entreprise_id = CAST(:ent AS uuid))
 ORDER BY d.id
 LIMIT :limite
"""


async def contenus_conserves(
    s: AsyncSession, *, apres: UUID | None, limite: int, entreprise_id: UUID | None = None
) -> list[ContenuConserve]:
    """Page suivante (par identifiant croissant) des contenus encore conservés.
    `entreprise_id` : restreint à une entreprise (tests sur la base partagée)."""
    lignes = await s.execute(
        text(_CONSERVES), {"apres": apres, "limite": limite, "ent": entreprise_id}
    )
    return [
        ContenuConserve(
            demande_id=lg.id,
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
    """Efface audio (référence), transcription ou texte tapé. Idempotent : un contenu déjà
    effacé (purge concurrente) ne compte pas. L'objet S3 est supprimé AVANT, par l'appelant."""
    if contenu.type_source == "VOCAL":
        ligne = (
            await s.execute(
                text(
                    "UPDATE enregistrement_vocal v "
                    "SET fichier_audio_url = NULL, transcription_texte = NULL, "
                    "audio_supprime_le = COALESCE(audio_supprime_le, now()), "
                    "transcription_supprimee_le = COALESCE(transcription_supprimee_le, now()) "
                    "FROM (SELECT id, fichier_audio_url IS NOT NULL AS audio, "
                    "      transcription_texte IS NOT NULL AS transcription "
                    "      FROM enregistrement_vocal WHERE id = :id FOR UPDATE) avant "
                    "WHERE v.id = avant.id "
                    "AND (avant.audio OR avant.transcription) "
                    "RETURNING avant.audio, avant.transcription"
                ),
                {"id": contenu.demande_id},
            )
        ).first()
        return Efface(audio=ligne.audio, transcription=ligne.transcription) if ligne else Efface()
    resultat = await s.execute(
        text(
            "UPDATE saisie_ecrite SET texte_saisi = NULL, texte_supprime_le = now() "
            "WHERE id = :id AND texte_saisi IS NOT NULL RETURNING id"
        ),
        {"id": contenu.demande_id},
    )
    return Efface(saisie=resultat.first() is not None)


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
