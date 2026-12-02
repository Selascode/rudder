"""Lecture des erreurs PostgreSQL remontées par SQLAlchemy (asyncpg)."""

from sqlalchemy.exc import DBAPIError

UNIQUE_VIOLATION = "23505"
CHECK_VIOLATION = "23514"
FOREIGN_KEY_VIOLATION = "23503"


def sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


def contrainte_violee(exc: DBAPIError, nom: str) -> bool:
    """Vrai si le message PostgreSQL cite la contrainte ``nom`` (unique, check, clé étrangère)."""
    return nom in str(exc.orig)
