"""Socle : santé de l'API, accès MinIO (bucket local) et Mailpit (SMTP) depuis le backend.

Nécessite la pile Docker locale (`docker compose up -d`).
"""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

import app.main as main_module
from app.core import smtp, storage
from app.core.config import get_settings
from app.core.smtp import SmtpUnavailableError, verifier_smtp
from app.core.storage import StorageError, verifier_bucket


async def test_bucket_local_accessible() -> None:
    await verifier_bucket()


async def test_bucket_inexistant_leve_storage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    autre = get_settings().model_copy(update={"S3_BUCKET_NAME": "rudder-bucket-inexistant"})
    monkeypatch.setattr(storage, "get_settings", lambda: autre)
    with pytest.raises(StorageError, match="rudder-bucket-inexistant"):
        await verifier_bucket()


async def test_smtp_joignable() -> None:
    banniere = await verifier_smtp()
    assert banniere.startswith("220")


async def test_smtp_injoignable_leve_erreur(monkeypatch: pytest.MonkeyPatch) -> None:
    ferme = get_settings().model_copy(update={"SMTP_HOST": "127.0.0.1", "SMTP_PORT": 1})
    monkeypatch.setattr(smtp, "get_settings", lambda: ferme)
    with pytest.raises(SmtpUnavailableError):
        await verifier_smtp()


async def test_health_503_si_base_injoignable(monkeypatch: pytest.MonkeyPatch) -> None:
    moteur_hs = create_async_engine("postgresql+asyncpg://app_user:x@127.0.0.1:1/rudder")
    monkeypatch.setattr(main_module, "get_engine", lambda _role: moteur_hs)
    try:
        transport = ASGITransport(app=main_module.app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
    finally:
        await moteur_hs.dispose()
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unavailable"}
