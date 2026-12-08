"""Accès SQL du module m6_documents (app_user, FORCE RLS) : `lien_partage_devis` et
`envoi_devis`, seules tables écrites ici. Les devis sont lus et marqués par le contrat de
m5. Le lien public est lu par `consulter_lien_partage()` (auth_user, SECURITY DEFINER).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession


async def creer_lien(
    s: AsyncSession, devis_id: UUID, utilisateur_id: UUID, token_hash: str, expire_le: datetime
) -> UUID:
    """Seule l'empreinte du jeton est stockée ; trg_lien_partage_garde exige un devis validé
    avec PDF (RG_01). `entreprise_id` vient du contexte transactionnel (RG_06)."""
    resultat = await s.execute(
        text(
            "INSERT INTO lien_partage_devis "
            "(entreprise_id, devis_id, cree_par_utilisateur_id, token_hash, expire_le) "
            "VALUES (app_entreprise_id(), :devis, :utilisateur, :hash, :expire) RETURNING id"
        ),
        {"devis": devis_id, "utilisateur": utilisateur_id, "hash": token_hash, "expire": expire_le},
    )
    lien_id: UUID = resultat.scalar_one()
    return lien_id


async def revoquer_lien(s: AsyncSession, lien_id: UUID) -> None:
    await s.execute(
        text("UPDATE lien_partage_devis SET revoque_le = now() WHERE id = :id"), {"id": lien_id}
    )


_INSERER_ENVOI = (
    "INSERT INTO envoi_devis (entreprise_id, devis_id, utilisateur_id, canal, destinataire) "
    "VALUES (app_entreprise_id(), :devis, :utilisateur, :canal, :dest) RETURNING id"
)


async def tracer_envoi(
    s: AsyncSession, devis_id: UUID, utilisateur_id: UUID, canal: str, destinataire: str
) -> UUID:
    resultat = await s.execute(
        text(_INSERER_ENVOI),
        {"devis": devis_id, "utilisateur": utilisateur_id, "canal": canal, "dest": destinataire},
    )
    envoi_id: UUID = resultat.scalar_one()
    return envoi_id


async def marquer_echec(s: AsyncSession, envoi_id: UUID, detail: str) -> None:
    """Seules colonnes modifiables par app_user (GRANT UPDATE par colonne du MPD)."""
    await s.execute(
        text(
            "UPDATE envoi_devis SET statut_envoi = 'ECHEC', erreur_detail = :detail WHERE id = :id"
        ),
        {"detail": detail, "id": envoi_id},
    )


async def consulter_lien(s: AsyncSession, token_hash: str) -> RowMapping | None:
    """Lien actif (ni expiré ni révoqué) : compte la consultation ; None sinon."""
    resultat = await s.execute(
        text("SELECT devis_id, pdf_url, numero_devis FROM consulter_lien_partage(:h)"),
        {"h": token_hash},
    )
    return resultat.mappings().first()


async def info_lien(s: AsyncSession, token_hash: str) -> RowMapping | None:
    """Infos publiques d'un devis depuis son lien de partage (auth_user, SECURITY DEFINER)."""
    resultat = await s.execute(
        text("SELECT * FROM info_lien_partage(:h)"),
        {"h": token_hash},
    )
    return resultat.mappings().first()


async def repondre_lien(
    s: AsyncSession, token_hash: str, decision: str, motif: str | None
) -> RowMapping | None:
    """Enregistre la décision (ACCEPTE / REFUSE + motif) depuis le lien public (US-32)."""
    resultat = await s.execute(
        text("SELECT * FROM repondre_lien_partage(:h, :d, :m)"),
        {"h": token_hash, "d": decision, "m": motif},
    )
    return resultat.mappings().first()
