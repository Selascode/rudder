"""Accès PostgreSQL multi-rôles (RG_06).

Un engine asynchrone et un pool dédiés par rôle applicatif :
  * ``app_user``        : API métier et worker IA, strictement soumis à FORCE RLS ;
  * ``auth_user``       : routes publiques (inscription, login, lien public) via
                          fonctions SECURITY DEFINER ;
  * ``backoffice_user`` : M7/M8, conteneur isolé.

Le rôle propriétaire (``DATABASE_URL_OWNER``) n'est JAMAIS utilisé ici : il est
réservé à Alembic (``alembic/env.py``).

Contexte tenant : à chaque transaction ``app_user``, ``set_config(..., true)``
positionne ``app.entreprise_id`` et ``app.utilisateur_id`` (lus par
``app_entreprise_id()`` / ``app_utilisateur_id()`` du MPD). Le paramètre ``true``
rend la valeur locale à la transaction : rien ne fuit vers la requête suivante
qui réutilise la même connexion du pool. Les services ne doivent donc jamais
appeler ``session.commit()`` eux-mêmes : sortir de la transaction ferait perdre
le contexte (comportement fail-closed : plus aucune ligne visible).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import DatabaseUrlVar, get_settings
from app.core.security import InvalidTokenError, decode_access_token


class DbRole(StrEnum):
    APP = "app_user"
    AUTH = "auth_user"
    BACKOFFICE = "backoffice_user"


_URL_VAR: dict[DbRole, DatabaseUrlVar] = {
    DbRole.APP: "DATABASE_URL_APP",
    DbRole.AUTH: "DATABASE_URL_AUTH",
    DbRole.BACKOFFICE: "DATABASE_URL_BACKOFFICE",
}

_POOL_SIZE: dict[DbRole, int] = {DbRole.APP: 10, DbRole.AUTH: 5, DbRole.BACKOFFICE: 2}

_engines: dict[DbRole, AsyncEngine] = {}
_sessionmakers: dict[DbRole, async_sessionmaker[AsyncSession]] = {}

_SET_TENANT_CONTEXT = text(
    "SELECT set_config('app.entreprise_id', :entreprise_id, true), "
    "set_config('app.utilisateur_id', :utilisateur_id, true)"
)


def get_engine(role: DbRole) -> AsyncEngine:
    """Engine du rôle, créé à la première demande.

    Lève ``MissingSettingError`` si l'URL du rôle est absente du conteneur
    (ex. back-office dans le conteneur API public).
    """
    engine = _engines.get(role)
    if engine is None:
        url = get_settings().database_url(_URL_VAR[role])
        engine = create_async_engine(
            url,
            pool_size=_POOL_SIZE[role],
            max_overflow=_POOL_SIZE[role],
            pool_pre_ping=True,
            connect_args={"server_settings": {"application_name": f"rudder-api:{role}"}},
        )
        _engines[role] = engine
    return engine


def get_sessionmaker(role: DbRole) -> async_sessionmaker[AsyncSession]:
    maker = _sessionmakers.get(role)
    if maker is None:
        maker = async_sessionmaker(get_engine(role), expire_on_commit=False)
        _sessionmakers[role] = maker
    return maker


async def dispose_engines() -> None:
    for engine in _engines.values():
        await engine.dispose()
    _engines.clear()
    _sessionmakers.clear()


# ---------------------------------------------------------------------------
# Transactions par rôle
# ---------------------------------------------------------------------------


@asynccontextmanager
async def tenant_transaction(
    entreprise_id: UUID, utilisateur_id: UUID | None = None
) -> AsyncIterator[AsyncSession]:
    """Transaction ``app_user`` avec contexte tenant injecté (RG_06).

    COMMIT à la sortie normale, ROLLBACK sur exception.
    """
    if not isinstance(entreprise_id, UUID):
        raise TypeError("entreprise_id doit être un UUID")
    if utilisateur_id is not None and not isinstance(utilisateur_id, UUID):
        raise TypeError("utilisateur_id doit être un UUID ou None")

    async with get_sessionmaker(DbRole.APP)() as session, session.begin():
        await session.execute(
            _SET_TENANT_CONTEXT,
            {
                "entreprise_id": str(entreprise_id),
                # '' -> NULL via NULLIF dans app_utilisateur_id() : acteur SYSTEME
                "utilisateur_id": str(utilisateur_id) if utilisateur_id else "",
            },
        )
        yield session


@asynccontextmanager
async def file_transaction() -> AsyncIterator[AsyncSession]:
    """Transaction ``app_user`` SANS contexte tenant, réservée à la file du worker IA.

    Fail-closed : la RLS n'y montre aucune ligne métier. Seule ``reclamer_demande()``
    (migration 0008, DEC-039) y est appelée ; le traitement se fait ensuite dans
    ``tenant_transaction`` avec l'entreprise de la demande.
    """
    async with get_sessionmaker(DbRole.APP)() as session, session.begin():
        yield session


@asynccontextmanager
async def auth_transaction() -> AsyncIterator[AsyncSession]:
    """Transaction ``auth_user`` (aucun accès direct aux tables, fonctions dédiées)."""
    async with get_sessionmaker(DbRole.AUTH)() as session, session.begin():
        yield session


@asynccontextmanager
async def backoffice_transaction(entreprise_id: UUID | None = None) -> AsyncIterator[AsyncSession]:
    """Transaction ``backoffice_user`` (M7/M8 uniquement, conteneur isolé).

    ``entreprise_id`` : l'équipe agit pour CE pilote (US-47) ; ``app.entreprise_id`` est posé
    localement pour que les services qui écrivent avec ``app_entreprise_id()`` (import du
    catalogue m3) visent cette entreprise. La politique ``backoffice_access`` ne filtre pas :
    ce contexte désigne la cible, il n'isole rien.
    """
    if entreprise_id is not None and not isinstance(entreprise_id, UUID):
        raise TypeError("entreprise_id doit être un UUID ou None")
    async with get_sessionmaker(DbRole.BACKOFFICE)() as session, session.begin():
        if entreprise_id is not None:
            await cibler_entreprise(session, entreprise_id)
        yield session


async def cibler_entreprise(session: AsyncSession, entreprise_id: UUID) -> None:
    """Pose ``app.entreprise_id`` pour le reste de la transaction ``backoffice_user`` en
    cours (``is_local = true``) : l'action et son entrée de journal restent atomiques."""
    if not isinstance(entreprise_id, UUID):
        raise TypeError("entreprise_id doit être un UUID")
    await session.execute(
        _SET_TENANT_CONTEXT, {"entreprise_id": str(entreprise_id), "utilisateur_id": ""}
    )


# ---------------------------------------------------------------------------
# Dépendances FastAPI
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TenantContext:
    entreprise_id: UUID
    utilisateur_id: UUID
    role: str


_bearer_scheme = HTTPBearer(auto_error=False, description="Access token JWT (POST /auth/login)")


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentification requise",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_tenant_context(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> TenantContext:
    """Contexte tenant extrait de l'access token JWT (``Authorization: Bearer``).

    Fail-closed : jeton absent, malformé, expiré ou de mauvais type => 401, la route
    métier n'est jamais exécutée sans tenant. Les identifiants viennent exclusivement
    du JWT signé, jamais d'un en-tête ou d'un corps de requête.
    """
    if credentials is None:
        raise _unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise _unauthorized() from None
    return TenantContext(
        entreprise_id=claims.entreprise_id,
        utilisateur_id=claims.utilisateur_id,
        role=claims.role,
    )


async def get_tenant_db(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> AsyncIterator[AsyncSession]:
    """Session ``app_user`` dans une transaction portant le contexte tenant."""
    async with tenant_transaction(ctx.entreprise_id, ctx.utilisateur_id) as session:
        yield session


async def get_auth_db() -> AsyncIterator[AsyncSession]:
    async with auth_transaction() as session:
        yield session
