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


# ---------------------------------------------------------------------------
# US-38 : Signature électronique simple (SES eIDAS)
# ---------------------------------------------------------------------------


async def creer_otp_signature(
    s: AsyncSession, token_hash: str, canal: str, code_hash: str, expire_le: datetime
) -> RowMapping | None:
    resultat = await s.execute(
        text(
            "SELECT * FROM creer_otp_signature("
            "CAST(:h AS char(64)), CAST(:c AS varchar(10)), CAST(:ch AS char(64)), :exp)"
        ),
        {"h": token_hash, "c": canal, "ch": code_hash, "exp": expire_le},
    )
    return resultat.mappings().first()


async def valider_otp_et_signer(
    s: AsyncSession,
    *,
    token_hash: str,
    code_hash: str,
    signataire_nom: str,
    signature_png_b64: str,
    hash_pdf_original: str,
    ip_hash: str,
    user_agent: str | None,
    mention_accord: str,
) -> RowMapping | None:
    resultat = await s.execute(
        text(
            "SELECT * FROM valider_otp_et_signer_devis("
            "CAST(:h AS char(64)), CAST(:ch AS char(64)), :nom, :png, "
            "CAST(:hash_orig AS char(64)), CAST(:ip AS char(64)), :ua, :mention)"
        ),
        {
            "h": token_hash,
            "ch": code_hash,
            "nom": signataire_nom,
            "png": signature_png_b64,
            "hash_orig": hash_pdf_original,
            "ip": ip_hash,
            "ua": user_agent,
            "mention": mention_accord,
        },
    )
    return resultat.mappings().first()


async def enregistrer_pdf_signe_public(
    s: AsyncSession, token_hash: str, pdf_signe_url: str, hash_pdf_signe: str
) -> None:
    await s.execute(
        text(
            "SELECT enregistrer_pdf_signe_public("
            "CAST(:h AS char(64)), CAST(:url AS varchar(512)), CAST(:hs AS char(64)))"
        ),
        {"h": token_hash, "url": pdf_signe_url, "hs": hash_pdf_signe},
    )


async def consulter_pdf_signe_public(s: AsyncSession, token_hash: str) -> RowMapping | None:
    resultat = await s.execute(
        text("SELECT * FROM consulter_pdf_signe_public(CAST(:h AS char(64)))"),
        {"h": token_hash},
    )
    return resultat.mappings().first()


async def lire_signature_devis(s: AsyncSession, devis_id: UUID) -> RowMapping | None:
    resultat = await s.execute(
        text(
            "SELECT id, devis_id, signataire_nom, signataire_email, signataire_telephone, "
            "canal_otp, otp_verifie_le, signature_png_b64, hash_pdf_original, hash_pdf_signe, "
            "pdf_signe_url, ip_hash, mention_accord, signe_le "
            "FROM signature_devis WHERE devis_id = :d"
        ),
        {"d": devis_id},
    )
    return resultat.mappings().first()


# ---------------------------------------------------------------------------
# US-37 : Relances devis
# ---------------------------------------------------------------------------


async def lister_relances(s: AsyncSession, devis_id: UUID) -> list[RowMapping]:
    resultat = await s.execute(
        text(
            "SELECT id, devis_id, numero_relance, canal, destinataire_email, statut, "
            "declenchee_par, planifiee_le, envoyee_le, message_personnalise, erreur, created_at "
            "FROM relance_devis WHERE devis_id = :d ORDER BY created_at DESC"
        ),
        {"d": devis_id},
    )
    return list(resultat.mappings().all())


async def compter_relances_actives(s: AsyncSession, devis_id: UUID) -> int:
    val = (
        await s.execute(
            text(
                "SELECT count(*) FROM relance_devis "
                "WHERE devis_id = :d AND statut IN ('PLANIFIEE', 'ENVOYEE')"
            ),
            {"d": devis_id},
        )
    ).scalar_one()
    return int(val)


async def inserer_relance(
    s: AsyncSession,
    *,
    devis_id: UUID,
    numero_relance: int,
    destinataire_email: str,
    statut: str,
    declenchee_par: str,
    message_personnalise: str | None,
) -> UUID:
    val = (
        await s.execute(
            text(
                "INSERT INTO relance_devis "
                "(entreprise_id, devis_id, numero_relance, canal, destinataire_email, statut, "
                " declenchee_par, message_personnalise) "
                "VALUES (app_entreprise_id(), :d, :num, 'EMAIL', :dest, :st, :par, :msg) "
                "RETURNING id"
            ),
            {
                "d": devis_id,
                "num": numero_relance,
                "dest": destinataire_email,
                "st": statut,
                "par": declenchee_par,
                "msg": message_personnalise,
            },
        )
    ).scalar_one()
    assert isinstance(val, UUID)
    return val


async def maj_relance(
    s: AsyncSession, relance_id: UUID, *, statut: str, erreur: str | None = None
) -> RowMapping:
    return (
        (
            await s.execute(
                text(
                    "UPDATE relance_devis SET statut = :st, "
                    "envoyee_le = CASE WHEN :est_envoyee "
                    "THEN now() ELSE envoyee_le END, "
                    "erreur = :err WHERE id = :id "
                    "RETURNING id, devis_id, numero_relance, canal, destinataire_email, statut, "
                    "declenchee_par, planifiee_le, envoyee_le, message_personnalise, erreur, "
                    "created_at"
                ),
                {
                    "st": statut,
                    "est_envoyee": statut == "ENVOYEE",
                    "err": erreur,
                    "id": relance_id,
                },
            )
        )
        .mappings()
        .one()
    )


async def lire_message_relance_entreprise(s: AsyncSession) -> str | None:
    val = (
        await s.execute(
            text("SELECT relances_message_defaut FROM entreprise WHERE id = app_entreprise_id()")
        )
    ).scalar_one_or_none()
    return str(val) if isinstance(val, str) and val.strip() else None
