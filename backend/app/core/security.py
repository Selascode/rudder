"""Primitives de sécurité transverses : mots de passe, jetons, JWT d'accès, hachage d'IP.

* Mots de passe : Argon2id via ``pwdlib``. Le hachage est CPU-intensif : il s'exécute
  dans un thread (``asyncio.to_thread``) pour ne pas bloquer la boucle d'événements.
* Jetons à usage unique (vérification email, reset MDP) et refresh tokens : valeur
  brute aléatoire (``secrets``) envoyée au client, SHA-256 hexadécimal stocké en base.
  Ces valeurs ont 256 bits d'entropie : un hachage rapide suffit (pas besoin d'Argon2).
* Access token : JWT HS256 court, portant le contexte tenant (``eid``) lu par
  ``get_tenant_context``.
* ``ip_hash`` : HMAC-SHA256 avec pepper dédié (minimisation RGPD, art. 5-1-c).
"""

import asyncio
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import MissingSettingError, get_settings

ACCESS_TOKEN_TYPE = "access"
_REQUIRED_CLAIMS = ["exp", "iat", "sub", "eid", "typ"]

_password_hash = PasswordHash((Argon2Hasher(),))

# Hash Argon2 d'un secret jetable : vérifié quand l'email est inconnu pour que le temps
# de réponse du login ne révèle pas l'existence du compte.
DUMMY_PASSWORD_HASH = _password_hash.hash(secrets.token_urlsafe(16))


class InvalidTokenError(Exception):
    """JWT absent de sens : signature, expiration, type ou claims invalides."""


# ---------------------------------------------------------------------------
# Mots de passe
# ---------------------------------------------------------------------------


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_password_hash.hash, password)


async def verify_password(password: str, password_hash: str) -> bool:
    """Vérifie un mot de passe. Un hash illisible (ex. ``ANONYMIZED``) vaut ``False``."""
    try:
        return await asyncio.to_thread(_password_hash.verify, password, password_hash)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Jetons opaques (email, reset MDP, refresh)
# ---------------------------------------------------------------------------


def generate_token() -> str:
    """Jeton brut aléatoire (256 bits), à transmettre au client une seule fois."""
    return secrets.token_urlsafe(32)


def sha256_hex(value: str) -> str:
    """Empreinte SHA-256 hexadécimale (64 caractères = ``char(64)`` du MPD)."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# JWT d'accès
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AccessClaims:
    utilisateur_id: UUID
    entreprise_id: UUID
    role: str


def _jwt_secret() -> str:
    secret = get_settings().JWT_SECRET_KEY
    if secret is None:
        raise MissingSettingError("JWT_SECRET_KEY n'est pas défini")
    return secret.get_secret_value()


def create_access_token(
    utilisateur_id: UUID, entreprise_id: UUID, role: str, *, now: datetime | None = None
) -> tuple[str, int]:
    """Retourne ``(jwt, durée de validité en secondes)``."""
    settings = get_settings()
    issued = now or datetime.now(UTC)
    ttl = timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(utilisateur_id),
        "eid": str(entreprise_id),
        "role": role,
        "typ": ACCESS_TOKEN_TYPE,
        "iat": issued,
        "exp": issued + ttl,
        "jti": uuid4().hex,
    }
    token = jwt.encode(payload, _jwt_secret(), algorithm=settings.JWT_ALGORITHM)
    return token, int(ttl.total_seconds())


def decode_access_token(token: str) -> AccessClaims:
    """Décode et valide un access token ; lève ``InvalidTokenError`` sinon."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            _jwt_secret(),
            # Liste blanche explicite : jamais l'algorithme annoncé par l'en-tête du jeton.
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": _REQUIRED_CLAIMS},
        )
        if payload["typ"] != ACCESS_TOKEN_TYPE:
            raise InvalidTokenError("type de jeton inattendu")
        return AccessClaims(
            utilisateur_id=UUID(payload["sub"]),
            entreprise_id=UUID(payload["eid"]),
            role=str(payload.get("role", "")),
        )
    except InvalidTokenError:
        raise
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise InvalidTokenError("jeton invalide ou expiré") from exc


# ---------------------------------------------------------------------------
# Hachage d'IP (consentements)
# ---------------------------------------------------------------------------


def hash_ip(ip: str | None) -> str | None:
    """HMAC-SHA256 hexadécimal (64 car.) de l'IP, ou ``None`` si l'IP est inconnue."""
    if not ip:
        return None
    pepper = get_settings().IP_HASH_PEPPER
    if pepper is None:
        raise MissingSettingError("IP_HASH_PEPPER n'est pas défini")
    return hmac.new(
        pepper.get_secret_value().encode("utf-8"), ip.encode("utf-8"), hashlib.sha256
    ).hexdigest()
