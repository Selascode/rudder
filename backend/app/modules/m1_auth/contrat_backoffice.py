"""Contrat de m1_auth pour le back-office M7 (US-47, US-49, DEC-046).

M7 n'écrit jamais dans `entreprise`, `utilisateur` ni `jeton_authentification` : il passe
par ces fonctions, appelées dans une transaction ``backoffice_user`` (politique
``backoffice_access``). Aucune ne lit d'empreinte de mot de passe ni de jeton (illisibles
pour ce rôle depuis la migration 0010) : l'état « en attente d'activation » vient de
`comptes_en_attente()`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m1_auth import repository as repo
from app.modules.m1_auth import tentatives
from app.modules.m1_auth.constants import ROLE_PROPRIETAIRE
from app.modules.m1_auth.schemas import EntrepriseOut
from app.modules.m1_auth.service import deposer_logo_entreprise, purger_fichiers_entreprise_s3

__all__ = [
    "AbonnementCloture",
    "AbonnementInchange",
    "CompteCree",
    "EmailDejaUtilise",
    "EntrepriseIntrouvable",
    "FeedbackBetaBo",
    "Pilote",
    "ProfilIncoherent",
    "SiretDejaUtilise",
    "StatistiquesComptes",
    "StatutAbonnement",
    "changer_abonnement",
    "cloturer_pilote",
    "creer_compte_pilote",
    "creer_jeton_activation",
    "deposer_logo_pilote",
    "effacer_tentatives_equipe",
    "lire_pilote",
    "lister_feedbacks_backoffice",
    "lister_pilotes",
    "purger_fichiers_entreprise_s3",
    "reserver_tentative_equipe",
    "statistiques_comptes",
]

StatutAbonnement = Literal["ACTIF", "SUSPENDU"]
# Doc 04, flux 8 : jamais un hash Argon2 valide, la connexion échoue tant que l'artisan n'a
# pas choisi son mot de passe par le lien d'invitation.
_MOT_DE_PASSE_EN_ATTENTE = "PENDING_ACTIVATION"
_JETON_ACTIVATION = "REINITIALISATION_MDP"


class EmailDejaUtilise(Exception):
    pass


class SiretDejaUtilise(Exception):
    pass


class EntrepriseIntrouvable(Exception):
    pass


class ProfilIncoherent(Exception):
    """Régime FRANCHISE_BASE avec un taux de TVA ou un numéro intracommunautaire."""


class AbonnementCloture(Exception):
    """Compte clôturé (RGPD, US-46) : son abonnement ne se rouvre jamais."""


class AbonnementInchange(Exception):
    pass


@dataclass(frozen=True, slots=True)
class CompteCree:
    entreprise_id: UUID
    utilisateur_id: UUID
    profil_complet: bool


@dataclass(frozen=True, slots=True)
class Pilote:
    """Fiche d'un pilote pour l'équipe : profil de l'entreprise et titulaire du compte, ni
    secret ni contenu métier."""

    entreprise_id: UUID
    nom_commercial: str | None
    siret: str | None
    statut_abonnement: str
    profil_complet: bool
    cree_le: datetime
    cloture_le: datetime | None
    contact_prenom: str | None
    contact_nom: str | None
    contact_email: str | None
    en_attente_activation: bool


@dataclass(frozen=True, slots=True)
class StatistiquesComptes:
    entreprises_par_statut: dict[str, int]
    utilisateurs: int


def _violation(exc: IntegrityError, nom: str) -> bool:
    return repo.sqlstate(exc) == repo.UNIQUE_VIOLATION and nom in str(exc.orig)


async def creer_compte_pilote(
    s: AsyncSession,
    *,
    entreprise: Mapping[str, Any],
    email: str,
    nom: str | None,
    prenom: str | None,
) -> CompteCree:
    """Entreprise (champs de `EntrepriseUpdate`, liste blanche du dépôt m1) et titulaire du
    compte, email vérifié par l'équipe, mot de passe à choisir (doc 04, flux 8).
    `statut_abonnement` : ACTIF par défaut (MPD)."""
    try:
        entreprise_id = repo._uuid(
            (
                await s.execute(text("INSERT INTO entreprise DEFAULT VALUES RETURNING id"))
            ).scalar_one()
        )
        ligne = (
            await repo.modifier_entreprise(s, entreprise_id, entreprise)
            if entreprise
            else await repo.lire_entreprise(s, entreprise_id)
        )
        utilisateur_id = repo._uuid(
            (
                await s.execute(
                    text(
                        "INSERT INTO utilisateur (entreprise_id, nom, prenom, email, "
                        "password_hash, email_verifie, role) VALUES "
                        "(:e, :nom, :prenom, lower(btrim(:email)), :attente, true, :role) "
                        "RETURNING id"
                    ),
                    {
                        "e": entreprise_id,
                        "nom": nom,
                        "prenom": prenom,
                        "email": email,
                        "attente": _MOT_DE_PASSE_EN_ATTENTE,
                        "role": ROLE_PROPRIETAIRE,
                    },
                )
            ).scalar_one()
        )
    except IntegrityError as exc:
        if _violation(exc, "uq_utilisateur_email"):
            raise EmailDejaUtilise from None
        if _violation(exc, "uq_entreprise_siret"):
            raise SiretDejaUtilise from None
        if repo.sqlstate(exc) == repo.CHECK_VIOLATION and "ck_entreprise_franchise" in str(
            exc.orig
        ):
            raise ProfilIncoherent from None
        raise
    if ligne is None:  # pragma: no cover - ligne insérée juste avant, dans la même transaction
        raise EntrepriseIntrouvable
    return CompteCree(entreprise_id, utilisateur_id, bool(ligne["profil_complet"]))


async def creer_jeton_activation(
    s: AsyncSession, entreprise_id: UUID, token_hash: str, heures: int
) -> str:
    """Invitation (re)envoyée au titulaire d'un compte pilote encore sans mot de passe :
    les invitations précédentes sont invalidées (comme `renouveler_jeton_auth`, 0003).
    Retourne l'email du destinataire. `EntrepriseIntrouvable` si aucun compte n'attend."""
    en_attente = await _en_attente(s, [entreprise_id])
    if entreprise_id not in en_attente:
        raise EntrepriseIntrouvable
    titulaire = (
        await s.execute(
            text(
                "SELECT id, email FROM utilisateur WHERE entreprise_id = :e "
                "AND role = :role AND supprime_le IS NULL ORDER BY created_at LIMIT 1"
            ),
            {"e": entreprise_id, "role": ROLE_PROPRIETAIRE},
        )
    ).one()
    await s.execute(
        text(
            "UPDATE jeton_authentification SET consomme_le = now() "
            "WHERE utilisateur_id = :u AND type_jeton = :t "
            "AND consomme_le IS NULL AND expire_le > now()"
        ),
        {"u": titulaire.id, "t": _JETON_ACTIVATION},
    )
    await s.execute(
        text(
            "INSERT INTO jeton_authentification "
            "(entreprise_id, utilisateur_id, type_jeton, token_hash, expire_le) "
            "VALUES (:e, :u, :t, :h, now() + make_interval(hours => :heures))"
        ),
        {
            "e": entreprise_id,
            "u": titulaire.id,
            "t": _JETON_ACTIVATION,
            "h": token_hash,
            "heures": heures,
        },
    )
    return str(titulaire.email)


async def changer_abonnement(
    s: AsyncSession, entreprise_id: UUID, nouveau: StatutAbonnement
) -> str:
    """ACTIF <-> SUSPENDU (US-49). Retourne l'ancien statut. Seul `backoffice_user` peut
    écrire cette colonne : `app_user` n'a pas le droit UPDATE dessus (MPD)."""
    ancien = (
        await s.execute(
            text("SELECT statut_abonnement FROM entreprise WHERE id = :e FOR UPDATE"),
            {"e": entreprise_id},
        )
    ).scalar_one_or_none()
    if ancien is None:
        raise EntrepriseIntrouvable
    if ancien == "CLOTURE":
        raise AbonnementCloture
    if ancien == nouveau:
        raise AbonnementInchange
    await s.execute(
        text("UPDATE entreprise SET statut_abonnement = :n WHERE id = :e"),
        {"n": nouveau, "e": entreprise_id},
    )
    return str(ancien)


async def deposer_logo_pilote(
    s: AsyncSession, entreprise_id: UUID, contenu: bytes
) -> EntrepriseOut:
    """Logo posé par l'équipe : mêmes contrôles que `PUT /entreprise/logo` (DEC-034)."""
    if await repo.lire_entreprise(s, entreprise_id) is None:
        raise EntrepriseIntrouvable
    return await deposer_logo_entreprise(s, entreprise_id, contenu)


async def _en_attente(s: AsyncSession, ids: Sequence[UUID]) -> set[UUID]:
    if not ids:
        return set()
    lignes = await s.execute(
        text("SELECT entreprise_id FROM comptes_en_attente(CAST(:ids AS uuid[]))"),
        {"ids": [str(i) for i in ids]},
    )
    return {repo._uuid(lg.entreprise_id) for lg in lignes}


_PILOTES = """
SELECT e.id, e.nom_commercial, e.siret, e.statut_abonnement, e.profil_complet, e.created_at,
       e.cloture_le, u.prenom, u.nom, u.email
  FROM entreprise e
  LEFT JOIN LATERAL (
        SELECT prenom, nom, email FROM utilisateur
         WHERE entreprise_id = e.id AND role = 'PROPRIETAIRE' AND supprime_le IS NULL
         ORDER BY created_at LIMIT 1
       ) u ON true
 WHERE (CAST(:id AS uuid) IS NULL OR e.id = CAST(:id AS uuid))
   AND (CAST(:statut AS text) IS NULL OR e.statut_abonnement = CAST(:statut AS text))
   AND (CAST(:q AS text) IS NULL
        OR normaliser_recherche(coalesce(e.nom_commercial, ''))
           LIKE '%' || normaliser_recherche(CAST(:q AS text)) || '%'
        OR e.siret LIKE '%' || regexp_replace(CAST(:q AS text), '\\s', '', 'g') || '%')
 ORDER BY e.created_at DESC
 LIMIT :limite
"""


async def lister_pilotes(
    s: AsyncSession,
    *,
    statut: str | None = None,
    recherche: str | None = None,
    limite: int = 200,
    entreprise_id: UUID | None = None,
) -> list[Pilote]:
    lignes = (
        await s.execute(
            text(_PILOTES),
            {"id": entreprise_id, "statut": statut, "q": recherche or None, "limite": limite},
        )
    ).all()
    attente = await _en_attente(s, [lg.id for lg in lignes])
    return [
        Pilote(
            entreprise_id=lg.id,
            nom_commercial=lg.nom_commercial,
            siret=lg.siret,
            statut_abonnement=lg.statut_abonnement,
            profil_complet=lg.profil_complet,
            cree_le=lg.created_at,
            cloture_le=lg.cloture_le,
            contact_prenom=lg.prenom,
            contact_nom=lg.nom,
            contact_email=lg.email,
            en_attente_activation=lg.id in attente,
        )
        for lg in lignes
    ]


async def lire_pilote(s: AsyncSession, entreprise_id: UUID) -> Pilote | None:
    pilotes = await lister_pilotes(s, entreprise_id=entreprise_id, limite=1)
    return pilotes[0] if pilotes else None


async def cloturer_pilote(
    s: AsyncSession, entreprise_id: UUID, *, membre_id: UUID, motif: str
) -> Pilote:
    """Clôture et anonymisation RGPD par l'équipe (US-46, migration 0013).
    Journalise atomiquement dans `journal_administration` sous `acteur_type = 'EQUIPE'`.
    La purge S3 (logos, audios) est exécutée par l'appelant après validation."""
    existant = await lire_pilote(s, entreprise_id)
    if existant is None:
        raise EntrepriseIntrouvable
    if existant.statut_abonnement == "CLOTURE":
        raise AbonnementCloture
    await s.execute(
        text("SELECT cloturer_compte_equipe(:eid, :mid, :motif)"),
        {"eid": entreprise_id, "mid": membre_id, "motif": motif},
    )
    cloture = await lire_pilote(s, entreprise_id)
    if cloture is None:  # pragma: no cover - existant juste au-dessus
        raise EntrepriseIntrouvable
    return cloture


async def statistiques_comptes(s: AsyncSession) -> StatistiquesComptes:
    par_statut = {
        str(lg.statut_abonnement): int(lg.n)
        for lg in await s.execute(
            text("SELECT statut_abonnement, count(*) AS n FROM entreprise GROUP BY 1")
        )
    }
    utilisateurs = await s.scalar(
        text("SELECT count(*) FROM utilisateur WHERE supprime_le IS NULL")
    )
    return StatistiquesComptes(par_statut, int(utilisateurs or 0))


@dataclass(frozen=True, slots=True)
class FeedbackBetaBo:
    id: UUID
    entreprise_id: UUID
    entreprise_nom: str | None
    utilisateur_email: str | None
    categorie: str
    note: int | None
    page: str
    plateforme: str
    viewport: str | None
    message: str
    created_at: datetime


async def lister_feedbacks_backoffice(
    s: AsyncSession, *, categorie: str | None = None, limite: int = 100
) -> list[FeedbackBetaBo]:
    """Retours bêta envoyés par les testeurs (sans contenu métier devis/clients)."""
    clauses = ["true"]
    params: dict[str, Any] = {"lim": max(1, min(limite, 200))}
    if categorie is not None:
        clauses.append("f.categorie = :cat")
        params["cat"] = categorie
    lignes = (
        await s.execute(
            text(
                "SELECT f.id, f.entreprise_id, e.nom_commercial AS entreprise_nom, "
                "       u.email AS utilisateur_email, f.categorie, f.note, f.page, "
                "       f.plateforme, f.viewport, f.message, f.created_at "
                "FROM feedback_beta f "
                "JOIN entreprise e ON e.id = f.entreprise_id "
                "JOIN utilisateur u ON u.id = f.utilisateur_id "
                f"WHERE {' AND '.join(clauses)} "
                "ORDER BY f.created_at DESC "
                "LIMIT :lim"
            ),
            params,
        )
    ).all()
    return [
        FeedbackBetaBo(
            id=lg.id,
            entreprise_id=lg.entreprise_id,
            entreprise_nom=lg.entreprise_nom,
            utilisateur_email=lg.utilisateur_email,
            categorie=lg.categorie,
            note=lg.note,
            page=lg.page,
            plateforme=lg.plateforme,
            viewport=lg.viewport,
            message=lg.message,
            created_at=lg.created_at,
        )
        for lg in lignes
    ]


# ---------------------------------------------------------------------------
# Essais de connexion de l'équipe (DEC-075)
# ---------------------------------------------------------------------------


async def reserver_tentative_equipe(s: AsyncSession, email: str, ip: str | None) -> None:
    """Compte un essai ou lève un 429. La transaction doit être validée AVANT la vérification
    des identifiants : un 401 levé dans la même transaction annulerait le comptage."""
    await tentatives.reserver(s, tentatives.EQUIPE, email, ip)


async def effacer_tentatives_equipe(s: AsyncSession, email: str, ip: str | None) -> None:
    await tentatives.effacer(s, tentatives.EQUIPE, email, ip)
