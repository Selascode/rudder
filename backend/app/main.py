import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import DbRole, dispose_engines, get_engine

logger = logging.getLogger(__name__)

HEALTH_DB_TIMEOUT_SECONDS = 3


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engines()


app = FastAPI(title=get_settings().APP_NAME, lifespan=lifespan)


@app.get("/health", tags=["socle"])
async def health() -> JSONResponse:
    """Vérifie la connectivité PostgreSQL sous ``app_user`` (sans contexte tenant :
    aucune donnée métier n'est lue)."""
    try:
        async with asyncio.timeout(HEALTH_DB_TIMEOUT_SECONDS):
            async with get_engine(DbRole.APP).connect() as conn:
                await conn.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Health check : PostgreSQL injoignable")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "degraded", "database": "unavailable"},
        )
    return JSONResponse(content={"status": "ok", "database": "ok"})
