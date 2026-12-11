import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import DbRole, dispose_engines, get_engine
from app.modules.m1_auth import router as m1_auth_router
from app.modules.m2_ia import router as m2_ia_router
from app.modules.m3_catalogue import router as m3_catalogue_router
from app.modules.m4_clients import router as m4_clients_router
from app.modules.m5_devis import router as m5_devis_router
from app.modules.m6_documents import router as m6_documents_router
from app.modules.m9_planning import router as m9_planning_router
from app.modules.m10_facturation import router as m10_facturation_router
from app.modules.m11_abonnement import router as m11_abonnement_router

logger = logging.getLogger(__name__)

HEALTH_DB_TIMEOUT_SECONDS = 3


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engines()


app = FastAPI(title=get_settings().APP_NAME, lifespan=lifespan)

# credentials=True : le refresh token voyage en cookie HttpOnly (origines explicites uniquement).
if get_settings().cors_origins_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

app.include_router(m1_auth_router)
app.include_router(m2_ia_router)
app.include_router(m3_catalogue_router)
app.include_router(m4_clients_router)
app.include_router(m5_devis_router)
app.include_router(m6_documents_router)
app.include_router(m9_planning_router)
app.include_router(m10_facturation_router)
app.include_router(m11_abonnement_router)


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
