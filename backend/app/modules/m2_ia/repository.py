"""Accès SQL du module m2_ia (rôle app_user, FORCE RLS).

Seules les tables du module sont écrites ici : `demande_source`, `enregistrement_vocal` et
`saisie_ecrite`. L'entreprise vient du contexte transactionnel (`app_entreprise_id()`).
Exception unique : `reclamer_demande()` (migration 0008), appelée HORS contexte tenant par
le worker, qui ne rend que des identifiants (DEC-039).
"""

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

_COLONNES = (
    "d.id, d.idempotency_key, d.type_source, d.statut, d.nb_tentatives, d.erreur_message, "
    "d.created_at, d.updated_at, d.notification_vue_le"
)
_DETAIL = (
    f"SELECT {_COLONNES}, COALESCE(v.transcription_texte, e.texte_saisi) AS texte, "
    "v.duree_secondes, v.fichier_audio_url, d.client_cite, d.type_client_cite, d.adresse_citee "
    "FROM demande_source d "
    "LEFT JOIN enregistrement_vocal v ON v.id = d.id "
    "LEFT JOIN saisie_ecrite e ON e.id = d.id"
)
LIMITE_LISTE = 50


async def par_cle(s: AsyncSession, idempotency_key: UUID) -> RowMapping | None:
    sql = text(f"SELECT {_COLONNES} FROM demande_source d WHERE d.idempotency_key = :cle")
    return (await s.execute(sql, {"cle": idempotency_key})).mappings().first()


async def lister(s: AsyncSession) -> list[RowMapping]:
    sql = text(
        f"SELECT {_COLONNES} FROM demande_source d "
        "ORDER BY d.created_at DESC, d.id DESC LIMIT :limite"
    )
    return list((await s.execute(sql, {"limite": LIMITE_LISTE})).mappings().all())


async def lire(
    s: AsyncSession, demande_id: UUID, *, verrouiller: bool = False
) -> RowMapping | None:
    sql = f"{_DETAIL} WHERE d.id = :id" + (" FOR UPDATE OF d" if verrouiller else "")
    return (await s.execute(text(sql), {"id": demande_id})).mappings().first()


async def inserer(
    s: AsyncSession, *, utilisateur_id: UUID, type_source: str, idempotency_key: UUID
) -> UUID | None:
    """Nouvelle demande ENVOYE ; None si la clé existe déjà (`uq_demande_idempotence`)."""
    sql = text(
        "INSERT INTO demande_source (entreprise_id, utilisateur_id, type_source, "
        "idempotency_key, statut) "
        "VALUES (app_entreprise_id(), :uid, :type, :cle, 'ENVOYE') "
        "ON CONFLICT (entreprise_id, idempotency_key) DO NOTHING RETURNING id"
    )
    params = {"uid": utilisateur_id, "type": type_source, "cle": idempotency_key}
    resultat: UUID | None = (await s.execute(sql, params)).scalar_one_or_none()
    return resultat


async def inserer_vocal(
    s: AsyncSession, demande_id: UUID, *, cle: str, duree_secondes: int, retention: timedelta
) -> None:
    """Audio stocké sous `cle` ; effacé au plus tard après `retention` (US-45, purge M8).
    `trg_vocal_consentement` (MPD) revérifie CGU et politique de confidentialité."""
    await s.execute(
        text(
            "INSERT INTO enregistrement_vocal (id, entreprise_id, fichier_audio_url, "
            "duree_secondes, date_suppression_prevue) "
            "VALUES (:id, app_entreprise_id(), :cle, :duree, now() + CAST(:retention AS interval))"
        ),
        {"id": demande_id, "cle": cle, "duree": duree_secondes, "retention": retention},
    )


async def inserer_ecrit(
    s: AsyncSession, demande_id: UUID, texte: str, *, retention: timedelta
) -> None:
    """Texte tapé ; effacé au plus tard après `retention`, comme un audio (DEC-041)."""
    await s.execute(
        text(
            "INSERT INTO saisie_ecrite (id, entreprise_id, texte_saisi, date_suppression_prevue) "
            "VALUES (:id, app_entreprise_id(), :texte, now() + CAST(:retention AS interval))"
        ),
        {"id": demande_id, "texte": texte, "retention": retention},
    )


async def changer_statut(
    s: AsyncSession,
    demande_id: UUID,
    *,
    de: tuple[str, ...],
    vers: str,
    erreur_message: str | None = None,
    echec: bool = False,
) -> bool:
    """Transition gardée : rien n'est écrit si la demande n'est plus dans un statut `de`
    (un autre worker l'a reprise ou terminée). `echec` compte une tentative ratée.
    Un passage en ENVOYE (« Réessayer ») réinitialise l'accusé de notification (US-11)."""
    resultat = await s.execute(
        text(
            "UPDATE demande_source SET statut = :vers, erreur_message = :message, "
            "nb_tentatives = nb_tentatives + CASE WHEN :echec THEN 1 ELSE 0 END, "
            "notification_vue_le = CASE WHEN :raz_notif THEN NULL "
            "ELSE notification_vue_le END "
            "WHERE id = :id AND statut = ANY(CAST(:de AS text[])) RETURNING id"
        ),
        {
            "id": demande_id,
            "de": list(de),
            "vers": vers,
            "message": erreur_message,
            "echec": echec,
            "raz_notif": vers == "ENVOYE",
        },
    )
    return resultat.first() is not None


async def marquer_notification_vue(s: AsyncSession, demande_id: UUID) -> RowMapping | None:
    """Marque comme vue la notification in-app d'une demande (US-11)."""
    sql = text(
        "UPDATE demande_source d SET notification_vue_le = COALESCE(d.notification_vue_le, now()) "
        f"WHERE d.id = :id RETURNING {_COLONNES}"
    )
    return (await s.execute(sql, {"id": demande_id})).mappings().first()


async def inserer_signalement(
    s: AsyncSession, demande_id: UUID, *, objet: str, commentaire: str | None
) -> RowMapping:
    """Enregistre un signalement d'erreur IA (US-12) sous RLS."""
    sql = text(
        "INSERT INTO signalement_ia (entreprise_id, demande_source_id, objet, commentaire) "
        "VALUES (app_entreprise_id(), :demande_id, :objet, :commentaire) "
        "RETURNING id, demande_source_id, objet, commentaire, created_at"
    )
    return (
        (
            await s.execute(
                sql, {"demande_id": demande_id, "objet": objet, "commentaire": commentaire}
            )
        )
        .mappings()
        .one()
    )


async def lister_signalements_demande(s: AsyncSession, demande_id: UUID) -> list[RowMapping]:
    sql = text(
        "SELECT id, demande_source_id, objet, commentaire, created_at "
        "FROM signalement_ia WHERE demande_source_id = :demande_id "
        "ORDER BY created_at DESC, id DESC"
    )
    return list((await s.execute(sql, {"demande_id": demande_id})).mappings().all())


async def enregistrer_transcription(s: AsyncSession, demande_id: UUID, texte: str) -> None:
    await s.execute(
        text("UPDATE enregistrement_vocal SET transcription_texte = :texte WHERE id = :id"),
        {"id": demande_id, "texte": texte},
    )


async def enregistrer_elements_cites(
    s: AsyncSession,
    demande_id: UUID,
    *,
    client: str | None,
    type_client: str | None,
    adresse: str | None,
) -> None:
    """Client, type et adresse relevés par l'IA (DEC-049). Écrits seulement si le texte
    source est encore conservé : effacés avec lui par la purge (`effacer_dictee()`, 0011),
    ils ne doivent jamais lui survivre."""
    await s.execute(
        text(
            "UPDATE demande_source d SET client_cite = :client, type_client_cite = :type, "
            "adresse_citee = :adresse "
            "WHERE d.id = :id AND ("
            "EXISTS (SELECT 1 FROM enregistrement_vocal v "
            "WHERE v.id = d.id AND v.transcription_texte IS NOT NULL) OR "
            "EXISTS (SELECT 1 FROM saisie_ecrite e "
            "WHERE e.id = d.id AND e.texte_saisi IS NOT NULL))"
        ),
        {"id": demande_id, "client": client, "type": type_client, "adresse": adresse},
    )


# ---------------------------------------------------------------------------
# File du worker (hors contexte tenant)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DemandeReclamee:
    demande_id: UUID
    entreprise_id: UUID
    utilisateur_id: UUID
    type_source: str
    statut: str  # TRANSCRIPTION, EXTRACTION, ou ERREUR (abandonnée après trop de reprises)


async def reclamer(
    s: AsyncSession, *, bail: timedelta, max_tentatives: int, entreprise_id: UUID | None
) -> DemandeReclamee | None:
    ligne = (
        (
            await s.execute(
                text("SELECT * FROM reclamer_demande(:bail, :max, :ent)"),
                {"bail": bail, "max": max_tentatives, "ent": entreprise_id},
            )
        )
        .mappings()
        .first()
    )
    if ligne is None:
        return None
    return DemandeReclamee(
        demande_id=ligne["demande_id"],
        entreprise_id=ligne["entreprise_id"],
        utilisateur_id=ligne["utilisateur_id"],
        type_source=ligne["type_source"],
        statut=ligne["statut"],
    )
