"""Tables propres au back-office : `membre_equipe` (migration 0010) et
`journal_administration` (ajout seul : trigger `trg_admin_immuable` du MPD).

Toujours dans une transaction ``backoffice_user``. Les tables des autres modules ne sont
jamais lues ni écrites ici : voir les contrats m1, m2, m3 et m5.
"""

import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.recherche import motif_contient

# ---------------------------------------------------------------------------
# Membres de l'équipe
# ---------------------------------------------------------------------------


async def membre_par_email(s: AsyncSession, email: str) -> RowMapping | None:
    return (
        (
            await s.execute(
                text(
                    "SELECT id, email, nom_affiche, password_hash, totp_secret, actif, "
                    "dernier_pas_totp FROM membre_equipe WHERE lower(email) = lower(btrim(:e)) "
                    "FOR UPDATE"
                ),
                {"e": email},
            )
        )
        .mappings()
        .first()
    )


async def membre_actif(s: AsyncSession, membre_id: UUID) -> RowMapping | None:
    return (
        (
            await s.execute(
                text(
                    "SELECT id, email, nom_affiche, notifications_lues_le "
                    "FROM membre_equipe WHERE id = :id AND actif"
                ),
                {"id": membre_id},
            )
        )
        .mappings()
        .first()
    )


async def lister_membres(s: AsyncSession) -> list[RowMapping]:
    return list(
        (
            await s.execute(
                text(
                    "SELECT id, email, nom_affiche, actif, derniere_connexion_le, created_at "
                    "FROM membre_equipe ORDER BY actif DESC, lower(nom_affiche), id"
                )
            )
        )
        .mappings()
        .all()
    )


async def lire_membre_password(s: AsyncSession, membre_id: UUID) -> str | None:
    val = (
        await s.execute(
            text("SELECT password_hash FROM membre_equipe WHERE id = :id AND actif"),
            {"id": membre_id},
        )
    ).scalar_one_or_none()
    return str(val) if isinstance(val, str) else None


async def maj_membre_profil(
    s: AsyncSession,
    membre_id: UUID,
    *,
    nom_affiche: str | None = None,
    password_hash: str | None = None,
) -> RowMapping | None:
    sets: list[str] = []
    params: dict[str, Any] = {"id": membre_id}
    if nom_affiche is not None:
        sets.append("nom_affiche = btrim(:nom)")
        params["nom"] = nom_affiche
    if password_hash is not None:
        sets.append("password_hash = :ph")
        params["ph"] = password_hash
    if not sets:
        return await membre_actif(s, membre_id)
    return (
        (
            await s.execute(
                text(
                    f"UPDATE membre_equipe SET {', '.join(sets)} WHERE id = :id AND actif "
                    "RETURNING id, email, nom_affiche, notifications_lues_le"
                ),
                params,
            )
        )
        .mappings()
        .first()
    )


async def marquer_notifications_lues(s: AsyncSession, membre_id: UUID) -> None:
    await s.execute(
        text("UPDATE membre_equipe SET notifications_lues_le = now() WHERE id = :id"),
        {"id": membre_id},
    )


async def desactiver_membre_par_id(s: AsyncSession, membre_id: UUID) -> bool:
    resultat = await s.execute(
        text("UPDATE membre_equipe SET actif = false WHERE id = :id AND actif RETURNING id"),
        {"id": membre_id},
    )
    return resultat.first() is not None


async def compter_membres_actifs(s: AsyncSession) -> int:
    res = await s.execute(text("SELECT count(*) FROM membre_equipe WHERE actif"))
    return int(res.scalar_one())


async def noter_connexion(s: AsyncSession, membre_id: UUID, pas_totp: int) -> None:
    await s.execute(
        text(
            "UPDATE membre_equipe SET derniere_connexion_le = now(), dernier_pas_totp = :p "
            "WHERE id = :id"
        ),
        {"p": pas_totp, "id": membre_id},
    )


async def creer_membre(
    s: AsyncSession, *, email: str, nom_affiche: str, password_hash: str, totp_secret: str
) -> UUID:
    resultat = (
        await s.execute(
            text(
                "INSERT INTO membre_equipe (email, nom_affiche, password_hash, totp_secret) "
                "VALUES (lower(btrim(:e)), btrim(:n), :h, :t) RETURNING id"
            ),
            {"e": email, "n": nom_affiche, "h": password_hash, "t": totp_secret},
        )
    ).scalar_one()
    if not isinstance(resultat, UUID):
        raise TypeError("UUID attendu")
    return resultat


async def desactiver_membre(s: AsyncSession, email: str) -> bool:
    resultat = await s.execute(
        text(
            "UPDATE membre_equipe SET actif = false WHERE lower(email) = lower(btrim(:e)) "
            "AND actif RETURNING id"
        ),
        {"e": email},
    )
    return resultat.first() is not None


# ---------------------------------------------------------------------------
# Journal d'administration
# ---------------------------------------------------------------------------


async def journaliser(
    s: AsyncSession,
    *,
    membre_id: UUID,
    entreprise_id: UUID,
    action: str,
    details: Mapping[str, Any],
) -> None:
    """Action de l'équipe (qui, quoi, quand, sur quelle entreprise), dans la MÊME transaction
    que l'action : l'une n'existe jamais sans l'autre."""
    await s.execute(
        text(
            "INSERT INTO journal_administration (entreprise_id, acteur_type, acteur_id, action, "
            "details) VALUES (:e, 'EQUIPE', :m, :a, CAST(:d AS jsonb))"
        ),
        {"e": entreprise_id, "m": membre_id, "a": action, "d": json.dumps(dict(details))},
    )


_JOURNAL = """
SELECT j.id, j.entreprise_id, e.nom_commercial, j.acteur_type, j.acteur_id, m.nom_affiche,
       j.action, j.details, j.horodatage
  FROM journal_administration j
  LEFT JOIN entreprise e ON e.id = j.entreprise_id
  LEFT JOIN membre_equipe m ON m.id = j.acteur_id AND j.acteur_type = 'EQUIPE'
 WHERE (CAST(:ent AS uuid) IS NULL OR j.entreprise_id = CAST(:ent AS uuid))
   AND (CAST(:acteur AS text) IS NULL OR j.acteur_type = CAST(:acteur AS text))
   AND (CAST(:action AS text) IS NULL OR j.action = CAST(:action AS text))
   AND (CAST(:avant AS timestamptz) IS NULL OR j.horodatage < CAST(:avant AS timestamptz))
   AND (
     CAST(:motif AS text) IS NULL
     OR normaliser_recherche(COALESCE(e.nom_commercial, ''))
        LIKE normaliser_recherche(CAST(:motif AS text)) ESCAPE '\\'
     OR normaliser_recherche(COALESCE(m.nom_affiche, ''))
        LIKE normaliser_recherche(CAST(:motif AS text)) ESCAPE '\\'
     OR normaliser_recherche(j.action)
        LIKE normaliser_recherche(CAST(:motif AS text)) ESCAPE '\\'
     OR normaliser_recherche(COALESCE(j.details::text, ''))
        LIKE normaliser_recherche(CAST(:motif AS text)) ESCAPE '\\'
   )
 ORDER BY j.horodatage DESC, j.id DESC
 LIMIT :limite
"""


async def lire_journal(
    s: AsyncSession,
    *,
    entreprise_id: UUID | None = None,
    acteur_type: str | None = None,
    action: str | None = None,
    avant: datetime | None = None,
    q: str | None = None,
    limite: int = 100,
) -> list[RowMapping]:
    motif = motif_contient(q.strip()) if q and q.strip() else None
    return list(
        (
            await s.execute(
                text(_JOURNAL),
                {
                    "ent": entreprise_id,
                    "acteur": acteur_type,
                    "action": action,
                    "avant": avant,
                    "motif": motif,
                    "limite": limite,
                },
            )
        )
        .mappings()
        .all()
    )
