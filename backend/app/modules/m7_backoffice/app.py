"""Application du back-office (DEC-046) : conteneur `backoffice`, distinct de l'API publique.

`uvicorn app.modules.m7_backoffice.app:app`. Seule `DATABASE_URL_BACKOFFICE` y est
définie (ni app_user, ni auth_user, ni owner) ; l'API publique (`app.main`) ne monte jamais
ces routes et ne reçoit jamais cette URL. Au démarrage, le secret des jetons de l'équipe
est exigé et doit différer de celui des artisans.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import MissingSettingError, get_settings
from app.core.database import DbRole, dispose_engines, get_engine
from app.modules.m7_backoffice.router import router

logger = logging.getLogger(__name__)

SECRET_LONGUEUR_MIN = 32
_DELAI_SANTE_SECONDES = 3


def verifier_configuration() -> None:
    """Arrêt immédiat si le secret des jetons de l'équipe manque, est court ou réutilise
    celui de l'API publique (un jeton d'artisan ouvrirait alors le back-office)."""
    reglages = get_settings()
    secret = reglages.BACKOFFICE_JWT_SECRET
    if secret is None:
        raise MissingSettingError("BACKOFFICE_JWT_SECRET n'est pas défini")
    valeur = secret.get_secret_value()
    if len(valeur) < SECRET_LONGUEUR_MIN:
        raise MissingSettingError(
            f"BACKOFFICE_JWT_SECRET doit compter au moins {SECRET_LONGUEUR_MIN} caractères"
        )
    public = reglages.JWT_SECRET_KEY
    if public is not None and public.get_secret_value() == valeur:
        raise MissingSettingError("BACKOFFICE_JWT_SECRET doit différer de JWT_SECRET_KEY")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    verifier_configuration()
    yield
    await dispose_engines()


app = FastAPI(
    title=f"{get_settings().APP_NAME} back-office",
    lifespan=lifespan,
    # Pas de documentation interactive publiée par ce conteneur hors développement.
    docs_url="/docs" if get_settings().APP_ENV == "development" else None,
    redoc_url=None,
    openapi_url="/openapi.json" if get_settings().APP_ENV == "development" else None,
)

_origines = [o.strip() for o in get_settings().BACKOFFICE_CORS_ORIGINS.split(",") if o.strip()]
if _origines:
    # Jeton porté par l'en-tête Authorization, jamais par cookie : pas de credentials.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origines,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

app.include_router(router)


@app.get("/health", tags=["socle"])
async def health() -> JSONResponse:
    """Connectivité PostgreSQL sous ``backoffice_user`` (aucune donnée lue)."""
    try:
        async with asyncio.timeout(_DELAI_SANTE_SECONDES):
            async with get_engine(DbRole.BACKOFFICE).connect() as conn:
                await conn.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Health check back-office : PostgreSQL injoignable")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "degraded", "database": "unavailable"},
        )
    return JSONResponse(content={"status": "ok", "database": "ok"})
