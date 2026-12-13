"""Accès aux données du module m1_auth (SQL brut paramétré).

Deux familles de fonctions, jamais mélangées :
  * « auth »   : session ``auth_user`` ; UNIQUEMENT des appels aux fonctions SECURITY
                 DEFINER du MPD / de la migration 0002 (aucun accès direct aux tables) ;
  * « tenant » : session ``app_user`` ouverte avec le contexte tenant (FORCE RLS).

Ce module n'écrit que dans les tables propriétaires de m1_auth (entreprise, utilisateur,
consentement_utilisateur, jeton_authentification, session_auth, tentative_connexion), cf.
isolation des modules.
"""

import json
from collections.abc import Mapping
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m1_auth.schemas import EntrepriseOut, EntrepriseUpdate, UtilisateurOut

UNIQUE_VIOLATION = "23505"
CHECK_VIOLATION = "23514"

_ENTREPRISE_COLONNES = ", ".join(EntrepriseOut.model_fields)
_UTILISATEUR_COLONNES = ", ".join(UtilisateurOut.model_fields)
# Colonnes modifiables = champs du schéma de PATCH (liste blanche : jamais une clé client).
_ENTREPRISE_MODIFIABLES = frozenset(EntrepriseUpdate.model_fields)


def _uuid(valeur: object) -> UUID:
    """Les résultats de ``text()`` ne sont pas typés par SQLAlchemy : le type renvoyé par
    PostgreSQL est vérifié à l'exécution plutôt que présumé."""
    if not isinstance(valeur, UUID):
        raise TypeError(f"UUID attendu, reçu {type(valeur).__name__}")
    return valeur


def _entier(valeur: object) -> int:
    if not isinstance(valeur, int) or isinstance(valeur, bool):
        raise TypeError(f"entier attendu, reçu {type(valeur).__name__}")
    return valeur


def sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


# ---------------------------------------------------------------------------
# auth_user : fonctions SECURITY DEFINER
# ---------------------------------------------------------------------------


async def creer_compte(
    s: AsyncSession, email: str, password_hash: str, nom: str | None, prenom: str | None
) -> tuple[UUID, UUID]:
    """Retourne ``(entreprise_id, utilisateur_id)``. ``IntegrityError`` 23505 si email pris."""
    row = (
        await s.execute(
            text(
                "SELECT entreprise_id, utilisateur_id FROM creer_compte(:email, :ph, :nom, :prenom)"
            ),
            {"email": email, "ph": password_hash, "nom": nom, "prenom": prenom},
        )
    ).one()
    return _uuid(row.entreprise_id), _uuid(row.utilisateur_id)


async def utilisateur_par_email(s: AsyncSession, email: str) -> RowMapping | None:
    row = (
        (
            await s.execute(
                text(
                    "SELECT id, entreprise_id, password_hash, email_verifie, role, "
                    "statut_abonnement FROM utilisateur_par_email(:email)"
                ),
                {"email": email},
            )
        )
        .mappings()
        .first()
    )
    return row


async def creer_jeton_auth(
    s: AsyncSession, utilisateur_id: UUID, type_jeton: str, token_hash: str, duree: timedelta
) -> UUID:
    resultat = (
        await s.execute(
            text("SELECT creer_jeton_auth(:uid, :type, :hash, :duree)"),
            {"uid": utilisateur_id, "type": type_jeton, "hash": token_hash, "duree": duree},
        )
    ).scalar_one()
    return _uuid(resultat)


async def renouveler_jeton_auth(
    s: AsyncSession,
    utilisateur_id: UUID,
    type_jeton: str,
    token_hash: str,
    duree: timedelta,
    delai_min: timedelta,
) -> UUID | None:
    """Invalide les jetons actifs du type et en crée un nouveau (migration 0003).

    ``None`` si l'utilisateur n'est pas éligible ou si le précédent jeton est trop récent.
    """
    resultat = (
        await s.execute(
            text("SELECT renouveler_jeton_auth(:uid, :type, :hash, :duree, :delai)"),
            {
                "uid": utilisateur_id,
                "type": type_jeton,
                "hash": token_hash,
                "duree": duree,
                "delai": delai_min,
            },
        )
    ).scalar_one()
    return None if resultat is None else _uuid(resultat)


async def consommer_jeton_auth(
    s: AsyncSession, token_hash: str, type_jeton: str, nouveau_password_hash: str | None = None
) -> UUID:
    """Retourne l'``utilisateur_id``. ``IntegrityError`` 23514 si jeton invalide/expiré/consommé."""
    resultat = (
        await s.execute(
            text("SELECT consommer_jeton_auth(:hash, :type, :ph)"),
            {"hash": token_hash, "type": type_jeton, "ph": nouveau_password_hash},
        )
    ).scalar_one()
    return _uuid(resultat)


async def creer_session(
    s: AsyncSession, utilisateur_id: UUID, token_hash: str, duree: timedelta
) -> UUID:
    resultat = (
        await s.execute(
            text("SELECT creer_session(:uid, :hash, :duree)"),
            {"uid": utilisateur_id, "hash": token_hash, "duree": duree},
        )
    ).scalar_one()
    return _uuid(resultat)


async def rotater_session(
    s: AsyncSession, ancien_hash: str, nouveau_hash: str, duree: timedelta
) -> RowMapping | None:
    """Session valide => ``{utilisateur_id, entreprise_id, role}`` ; sinon ``None``."""
    return (
        (
            await s.execute(
                text(
                    "SELECT utilisateur_id, entreprise_id, role "
                    "FROM rotater_session(:ancien, :nouveau, :duree)"
                ),
                {"ancien": ancien_hash, "nouveau": nouveau_hash, "duree": duree},
            )
        )
        .mappings()
        .first()
    )


async def revoquer_session(s: AsyncSession, token_hash: str) -> None:
    await s.execute(text("SELECT revoquer_session(:hash)"), {"hash": token_hash})


async def revoquer_sessions_utilisateur(s: AsyncSession, utilisateur_id: UUID) -> int:
    resultat = (
        await s.execute(text("SELECT revoquer_sessions_utilisateur(:uid)"), {"uid": utilisateur_id})
    ).scalar_one()
    return _entier(resultat)


# Essais de connexion (migration 0023) : appelables aussi sous ``backoffice_user`` (M7).


async def reserver_tentative_connexion(
    s: AsyncSession, compte_hash: str, ip_hash: str | None, utilisateur_id: UUID | None
) -> int:
    """0 si l'essai est admis (et compté), sinon le nombre de secondes à attendre."""
    resultat = (
        await s.execute(
            text("SELECT reserver_tentative_connexion(:compte, :ip, :uid)"),
            {"compte": compte_hash, "ip": ip_hash, "uid": utilisateur_id},
        )
    ).scalar_one()
    return _entier(resultat)


async def effacer_tentatives_connexion(
    s: AsyncSession, compte_hash: str, ip_hash: str | None
) -> None:
    await s.execute(
        text("SELECT effacer_tentatives_connexion(:compte, :ip)"),
        {"compte": compte_hash, "ip": ip_hash},
    )


async def effacer_tentatives_utilisateur(s: AsyncSession, utilisateur_id: UUID) -> None:
    await s.execute(text("SELECT effacer_tentatives_utilisateur(:uid)"), {"uid": utilisateur_id})


# ---------------------------------------------------------------------------
# app_user : contexte tenant + FORCE RLS
# ---------------------------------------------------------------------------


async def lire_utilisateur(s: AsyncSession, utilisateur_id: UUID) -> RowMapping | None:
    return (
        (
            await s.execute(
                text(f"SELECT {_UTILISATEUR_COLONNES} FROM utilisateur WHERE id = :id"),
                {"id": utilisateur_id},
            )
        )
        .mappings()
        .first()
    )


async def lire_entreprise(s: AsyncSession, entreprise_id: UUID) -> RowMapping | None:
    return (
        (
            await s.execute(
                text(f"SELECT {_ENTREPRISE_COLONNES} FROM entreprise WHERE id = :id"),
                {"id": entreprise_id},
            )
        )
        .mappings()
        .first()
    )


async def modifier_entreprise(
    s: AsyncSession, entreprise_id: UUID, champs: Mapping[str, Any]
) -> RowMapping | None:
    """UPDATE partiel ; ``RETURNING`` relit ``profil_complet`` recalculé par PostgreSQL.

    Les noms de colonnes sont validés contre la liste blanche du schéma : seules les
    valeurs sont liées en paramètres, aucune donnée client n'entre dans le SQL.
    """
    inconnus = set(champs) - _ENTREPRISE_MODIFIABLES
    if inconnus or not champs:
        raise ValueError(f"Colonnes non modifiables ou absentes : {sorted(inconnus)}")
    params: dict[str, Any] = {**champs, "_id": entreprise_id}
    if "autres_assurances" in params:
        valeur = params["autres_assurances"]
        params["autres_assurances"] = json.dumps(valeur if valeur is not None else [])
    affectations = ", ".join(
        "autres_assurances = CAST(:autres_assurances AS jsonb)"
        if col == "autres_assurances"
        else f"{col} = :{col}"
        for col in champs
    )
    return (
        (
            await s.execute(
                text(
                    f"UPDATE entreprise SET {affectations} WHERE id = :_id "
                    f"RETURNING {_ENTREPRISE_COLONNES}"
                ),
                params,
            )
        )
        .mappings()
        .first()
    )


async def maj_preferences_utilisateur(
    s: AsyncSession, utilisateur_id: UUID, *, notifications_email_actives: bool
) -> RowMapping | None:
    """Met à jour l'interrupteur de notifications e-mail (US-11, colonne autorisée par 0012)."""
    return (
        (
            await s.execute(
                text(
                    "UPDATE utilisateur SET notifications_email_actives = :actif "
                    "WHERE id = :id AND supprime_le IS NULL "
                    f"RETURNING {_UTILISATEUR_COLONNES}"
                ),
                {"actif": notifications_email_actives, "id": utilisateur_id},
            )
        )
        .mappings()
        .first()
    )


async def lire_password_hash(s: AsyncSession, utilisateur_id: UUID) -> str | None:
    """Empreinte du mot de passe de l'utilisateur courant sous RLS (clôture US-46)."""
    val = (
        await s.execute(
            text("SELECT password_hash FROM utilisateur WHERE id = :id AND supprime_le IS NULL"),
            {"id": utilisateur_id},
        )
    ).scalar_one_or_none()
    return str(val) if isinstance(val, str) else None


async def cloturer_mon_compte(s: AsyncSession) -> None:
    """Clôture et anonymisation atomiques du compte courant (`cloturer_mon_compte()`, 0013)."""
    await s.execute(text("SELECT cloturer_mon_compte()"))


async def definir_logo(s: AsyncSession, entreprise_id: UUID, cle: str | None) -> RowMapping | None:
    """Pose (ou efface) la clé S3 du logo : colonne fixe, jamais fournie par le client."""
    return (
        (
            await s.execute(
                text(
                    "UPDATE entreprise SET logo_url = :cle WHERE id = :id "
                    f"RETURNING {_ENTREPRISE_COLONNES}"
                ),
                {"cle": cle, "id": entreprise_id},
            )
        )
        .mappings()
        .first()
    )


async def inserer_consentement(
    s: AsyncSession,
    entreprise_id: UUID,
    utilisateur_id: UUID,
    type_consentement: str,
    version_document: str,
    ip_hash: str | None,
    user_agent: str | None,
) -> RowMapping:
    return (
        (
            await s.execute(
                text(
                    "INSERT INTO consentement_utilisateur "
                    "(entreprise_id, utilisateur_id, type_consentement, version_document, "
                    " ip_hash, user_agent) "
                    "VALUES (:eid, :uid, :type, :version, :ip_hash, :ua) "
                    "RETURNING id, type_consentement, version_document, accepte_le, revoque_le"
                ),
                {
                    "eid": entreprise_id,
                    "uid": utilisateur_id,
                    "type": type_consentement,
                    "version": version_document,
                    "ip_hash": ip_hash,
                    "ua": user_agent,
                },
            )
        )
        .mappings()
        .one()
    )


async def revoquer_consentements(
    s: AsyncSession, utilisateur_id: UUID, type_consentement: str
) -> int:
    """Pose `revoque_le` sur les consentements actifs de ce type (seule colonne modifiable
    par app_user ; trg_consentement_garde refuse toute autre modification)."""
    result = await s.execute(
        text(
            "UPDATE consentement_utilisateur SET revoque_le = now() "
            "WHERE utilisateur_id = :uid AND type_consentement = :type AND revoque_le IS NULL "
            "RETURNING id"
        ),
        {"uid": utilisateur_id, "type": type_consentement},
    )
    return len(result.all())


async def lister_consentements(s: AsyncSession, utilisateur_id: UUID) -> list[RowMapping]:
    result = await s.execute(
        text(
            "SELECT id, type_consentement, version_document, accepte_le, revoque_le "
            "FROM consentement_utilisateur WHERE utilisateur_id = :uid "
            "ORDER BY accepte_le DESC, id DESC"
        ),
        {"uid": utilisateur_id},
    )
    return list(result.mappings().all())


# ---------------------------------------------------------------------------
# US-03 : Équipe multi-utilisateurs & US-37 : Relances
# ---------------------------------------------------------------------------


async def lister_membres_equipe(s: AsyncSession, entreprise_id: UUID) -> list[RowMapping]:
    result = await s.execute(
        text(
            "SELECT id, email, nom, prenom, role, email_verifie, created_at "
            "FROM utilisateur WHERE entreprise_id = :eid AND supprime_le IS NULL "
            "ORDER BY created_at ASC, id ASC"
        ),
        {"eid": entreprise_id},
    )
    return list(result.mappings().all())


async def inviter_collaborateur(
    s: AsyncSession,
    *,
    email: str,
    nom: str | None,
    prenom: str | None,
    role: str,
    token_hash: str,
    duree: timedelta,
) -> UUID:
    from datetime import UTC, datetime

    expire_le = datetime.now(UTC) + duree
    val = (
        await s.execute(
            text(
                "SELECT inviter_collaborateur("
                "CAST(:email AS varchar), CAST(:nom AS varchar), CAST(:prenom AS varchar), "
                "CAST(:role AS varchar), CAST(:hash AS char(64)), :expire_le)"
            ),
            {
                "email": email,
                "nom": nom,
                "prenom": prenom,
                "role": role,
                "hash": token_hash,
                "expire_le": expire_le,
            },
        )
    ).scalar_one()
    return _uuid(val)


async def modifier_role_utilisateur(
    s: AsyncSession, utilisateur_id: UUID, role: str
) -> RowMapping:
    return (
        (
            await s.execute(
                text(
                    "SELECT id, email, nom, prenom, role, email_verifie, created_at "
                    "FROM modifier_role_utilisateur(:uid, CAST(:role AS varchar))"
                ),
                {"uid": utilisateur_id, "role": role},
            )
        )
        .mappings()
        .one()
    )


async def revoquer_collaborateur(s: AsyncSession, utilisateur_id: UUID) -> None:
    await s.execute(text("SELECT revoquer_collaborateur(:uid)"), {"uid": utilisateur_id})


async def accepter_invitation_collaborateur(
    s: AsyncSession, token_hash: str, password_hash: str
) -> RowMapping:
    return (
        (
            await s.execute(
                text(
                    "SELECT utilisateur_id, entreprise_id, email, role "
                    "FROM accepter_invitation_collaborateur("
                    "CAST(:hash AS char(64)), CAST(:ph AS varchar))"
                ),
                {"hash": token_hash, "ph": password_hash},
            )
        )
        .mappings()
        .one()
    )


async def lire_relances_entreprise(s: AsyncSession, entreprise_id: UUID) -> RowMapping | None:
    return (
        (
            await s.execute(
                text(
                    "SELECT relances_auto_actives, relances_delais_jours, relances_max, "
                    "relances_message_defaut FROM entreprise WHERE id = :id"
                ),
                {"id": entreprise_id},
            )
        )
        .mappings()
        .first()
    )


async def modifier_relances_entreprise(
    s: AsyncSession, entreprise_id: UUID, champs: Mapping[str, Any]
) -> RowMapping | None:
    autorises = frozenset(
        {
            "relances_auto_actives",
            "relances_delais_jours",
            "relances_max",
            "relances_message_defaut",
        }
    )
    inconnus = set(champs) - autorises
    if inconnus or not champs:
        raise ValueError(f"Colonnes relances invalides : {sorted(inconnus)}")
    affectations = ", ".join(f"{col} = :{col}" for col in champs)
    return (
        (
            await s.execute(
                text(
                    f"UPDATE entreprise SET {affectations} WHERE id = :_id "
                    "RETURNING relances_auto_actives, relances_delais_jours, "
                    "relances_max, relances_message_defaut"
                ),
                {**champs, "_id": entreprise_id},
            )
        )
        .mappings()
        .first()
    )
