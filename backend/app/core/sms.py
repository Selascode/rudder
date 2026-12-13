"""Envoi de SMS transactionnels (OTP signature électronique US-38).

* ``simulateur`` : enregistrement en mémoire, refusé hors développement (DEC-072).
* ``http`` : appel JSON vers une passerelle SMS configurée par ``SMS_API_URL`` / ``SMS_API_KEY``.
"""

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import MissingSettingError, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OutgoingSms:
    to: str
    message: str


class SmsSender(Protocol):
    async def send(self, sms: OutgoingSms) -> None: ...


class SimulateurSmsSender:
    """Adaptateur local sans réseau : journalise l'envoi sans jamais exposer le code OTP."""

    def __init__(self) -> None:
        self.envoyes: list[OutgoingSms] = []

    async def send(self, sms: OutgoingSms) -> None:
        get_settings().refuser_simulateur("SMS_PROVIDER")
        self.envoyes.append(sms)
        logger.info("SMS simulé vers ***%s (%d car.)", sms.to[-2:], len(sms.message))


class HttpSmsSender:
    """Adaptateur HTTP générique (Brevo / OVH / Scaleway / Twilio-proxy)."""

    async def send(self, sms: OutgoingSms) -> None:
        settings = get_settings()
        if not settings.SMS_API_URL:
            raise MissingSettingError("SMS_API_URL requis lorsque SMS_PROVIDER=http")
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if settings.SMS_API_KEY is not None:
            headers["Authorization"] = f"Bearer {settings.SMS_API_KEY.get_secret_value()}"
        payload = {
            "to": sms.to,
            "sender": settings.SMS_SENDER,
            "message": sms.message,
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(settings.SMS_API_URL, json=payload, headers=headers)
            resp.raise_for_status()


def get_sms_sender() -> SmsSender:
    provider = get_settings().SMS_PROVIDER.strip().lower()
    if provider == "http":
        return HttpSmsSender()
    return SimulateurSmsSender()
