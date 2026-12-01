"""Sonde de joignabilité du relais SMTP (Mailpit en local, Scaleway TEM en production).

Sans dépendance : ouverture TCP, lecture de la bannière ``220`` puis ``QUIT``.
L'envoi réel des emails relève de M1 (`aiosmtplib`, cf. feat/m1-auth).
"""

import asyncio

from app.core.config import MissingSettingError, get_settings

SMTP_PROBE_TIMEOUT_SECONDS = 3.0


class SmtpUnavailableError(RuntimeError):
    """Relais SMTP injoignable ou réponse inattendue."""


async def verifier_smtp() -> str:
    """Retourne la bannière du serveur SMTP ; lève ``SmtpUnavailableError`` sinon."""
    s = get_settings()
    if not s.SMTP_HOST:
        raise MissingSettingError("SMTP_HOST n'est pas défini : relais SMTP indisponible.")

    try:
        async with asyncio.timeout(SMTP_PROBE_TIMEOUT_SECONDS):
            reader, writer = await asyncio.open_connection(s.SMTP_HOST, s.SMTP_PORT)
            try:
                banniere = (await reader.readline()).decode("ascii", errors="replace").strip()
                writer.write(b"QUIT\r\n")
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()
    except (OSError, TimeoutError) as exc:
        raise SmtpUnavailableError(f"SMTP {s.SMTP_HOST}:{s.SMTP_PORT} injoignable") from exc

    if not banniere.startswith("220"):
        raise SmtpUnavailableError(f"Bannière SMTP inattendue : {banniere!r}")
    return banniere
