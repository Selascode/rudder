"""Second facteur des membres de l'équipe : codes TOTP (RFC 6238, HMAC-SHA1, 6 chiffres, pas
de 30 s), compatibles avec les applications d'authentification courantes (DEC-046).

Bibliothèque standard seulement. Un code est accepté sur le pas courant et ses deux voisins
(décalage d'horloge) ; l'appelant refuse ensuite tout pas déjà utilisé (rejeu).
"""

import base64
import hashlib
import hmac
import secrets
import struct
from datetime import UTC, datetime
from urllib.parse import quote

PAS_SECONDES = 30
CHIFFRES = 6
EMETTEUR = "Rudder back-office"


def generer_secret() -> str:
    """Secret aléatoire de 160 bits, en base32 sans « = » (format des applications)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _cle(secret: str) -> bytes:
    return base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)


def pas(instant: datetime) -> int:
    return int(instant.timestamp()) // PAS_SECONDES


def code(secret: str, numero_pas: int) -> str:
    """HOTP (RFC 4226) du pas `numero_pas`."""
    empreinte = hmac.new(_cle(secret), struct.pack(">Q", numero_pas), hashlib.sha1).digest()
    decalage = empreinte[-1] & 0x0F
    valeur = struct.unpack(">I", empreinte[decalage : decalage + 4])[0] & 0x7FFFFFFF
    return str(valeur % 10**CHIFFRES).zfill(CHIFFRES)


def verifier(secret: str, saisi: str, *, maintenant: datetime | None = None) -> int | None:
    """Pas correspondant au code saisi (courant, précédent ou suivant), sinon None.
    Comparaison en temps constant."""
    saisi = saisi.strip().replace(" ", "")
    if len(saisi) != CHIFFRES or not saisi.isdigit():
        return None
    courant = pas(maintenant or datetime.now(UTC))
    trouve = None
    for candidat in (courant - 1, courant, courant + 1):
        if hmac.compare_digest(code(secret, candidat), saisi):
            trouve = candidat
    return trouve


def uri_provisionnement(secret: str, email: str) -> str:
    """URI `otpauth://` à transformer en QR code pour l'application d'authentification."""
    libelle = quote(f"{EMETTEUR}:{email}")
    return (
        f"otpauth://totp/{libelle}?secret={secret}&issuer={quote(EMETTEUR)}"
        f"&algorithm=SHA1&digits={CHIFFRES}&period={PAS_SECONDES}"
    )
