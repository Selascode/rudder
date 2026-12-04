"""Jeton des membres de l'équipe (DEC-046) : JWT HS256 signé par `BACKOFFICE_JWT_SECRET`,
distinct du secret de l'API publique ; audience et type propres. Un jeton d'artisan n'ouvre
donc jamais le back-office, et inversement. Le membre est relu à chaque requête : un compte
désactivé perd l'accès immédiatement.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import MissingSettingError, get_settings
from app.core.database import backoffice_transaction
from app.modules.m7_backoffice import repository as repo

AUDIENCE = "rudder-backoffice"
TYPE_JETON = "equipe"
_ALGORITHME = "HS256"


@dataclass(frozen=True, slots=True)
class Membre:
    id: UUID
    nom_affiche: str


def _secret() -> str:
    secret = get_settings().BACKOFFICE_JWT_SECRET
    if secret is None:
        raise MissingSettingError("BACKOFFICE_JWT_SECRET n'est pas défini")
    return secret.get_secret_value()


def creer_jeton(membre_id: UUID, *, maintenant: datetime | None = None) -> tuple[str, int]:
    duree = timedelta(minutes=get_settings().BACKOFFICE_JWT_EXPIRE_MINUTES)
    emis = maintenant or datetime.now(UTC)
    charge = {
        "sub": str(membre_id),
        "typ": TYPE_JETON,
        "aud": AUDIENCE,
        "iat": emis,
        "exp": emis + duree,
        "jti": uuid4().hex,
    }
    return jwt.encode(charge, _secret(), algorithm=_ALGORITHME), int(duree.total_seconds())


def _refus() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Session du back-office expirée ou invalide",
        headers={"WWW-Authenticate": "Bearer"},
    )


def lire_jeton(jeton: str) -> UUID:
    try:
        charge = jwt.decode(
            jeton,
            _secret(),
            algorithms=[_ALGORITHME],
            audience=AUDIENCE,
            options={"require": ["exp", "iat", "sub", "aud", "typ"]},
        )
        if charge.get("typ") != TYPE_JETON:
            raise _refus()
        return UUID(str(charge["sub"]))
    except (jwt.PyJWTError, ValueError):
        raise _refus() from None


_bearer = HTTPBearer(auto_error=False)


async def session_equipe(
    identifiants: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AsyncIterator[tuple[Membre, AsyncSession]]:
    """Membre authentifié et transaction ``backoffice_user`` de la requête : l'action et son
    entrée de journal sont validées ensemble, ou annulées ensemble."""
    if identifiants is None or identifiants.scheme.lower() != "bearer":
        raise _refus()
    membre_id = lire_jeton(identifiants.credentials)
    async with backoffice_transaction() as s:
        ligne = await repo.membre_actif(s, membre_id)
        if ligne is None:
            raise _refus()
        yield Membre(id=ligne["id"], nom_affiche=ligne["nom_affiche"]), s


# scope="function" : la transaction est validée AVANT l'envoi de la réponse (et donc avant
# les tâches de fond comme l'email d'invitation) ; un échec au COMMIT donne une erreur, jamais
# un faux succès.
SessionEquipe = Annotated[tuple[Membre, AsyncSession], Depends(session_equipe, scope="function")]
