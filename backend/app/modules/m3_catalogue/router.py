"""Routes /prestations et /catalogue (rôle app_user + FORCE RLS, contexte tenant issu du JWT)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.modules.m3_catalogue import service
from app.modules.m3_catalogue.import_csv import TAILLE_MAX_OCTETS, modele_csv
from app.modules.m3_catalogue.schemas import (
    PrestationCreate,
    PrestationOut,
    PrestationUpdate,
    ResultatImport,
)

prestations = APIRouter(prefix="/prestations", tags=["catalogue"])
catalogue = APIRouter(prefix="/catalogue", tags=["catalogue"])

TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]
Connecte = Annotated[TenantContext, Depends(get_tenant_context)]


@prestations.get("", response_model=list[PrestationOut])
async def lister_prestations(
    s: TenantDb,
    q: Annotated[str | None, Query(max_length=100, description="Contient (casse ignorée)")] = None,
    inclure_inactives: bool = False,
    actif: Annotated[
        bool | None,
        Query(description="Filtre exact (prioritaire sur inclure_inactives) : false = désactivées"),
    ] = None,
    decalage: Annotated[
        int, Query(ge=0, le=100_000, description="Prestations à sauter (page suivante)")
    ] = 0,
) -> list[PrestationOut]:
    """Prestations de l'entreprise, triées par désignation (200 au plus par page)."""
    return await service.lister(
        s, q=q, inclure_inactives=inclure_inactives, actif=actif, decalage=decalage
    )


@prestations.post("", response_model=PrestationOut, status_code=status.HTTP_201_CREATED)
async def creer_prestation(data: PrestationCreate, s: TenantDb) -> PrestationOut:
    return await service.creer(s, data)


@prestations.get("/{prestation_id}", response_model=PrestationOut)
async def lire_prestation(prestation_id: UUID, s: TenantDb) -> PrestationOut:
    return await service.lire(s, prestation_id)


@prestations.patch("/{prestation_id}", response_model=PrestationOut)
async def modifier_prestation(
    prestation_id: UUID, data: PrestationUpdate, s: TenantDb
) -> PrestationOut:
    return await service.modifier(s, prestation_id, data)


@catalogue.get(
    "/modele-csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}},
)
async def telecharger_modele_csv(_: Connecte) -> Response:
    """Modèle d'import (US-23) : en-tête seul, séparateur « ; », UTF-8 avec BOM."""
    return Response(
        content=modele_csv(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="modele-catalogue-rudder.csv"'},
    )


@catalogue.post("/import-csv", response_model=ResultatImport)
async def importer_csv(
    fichier: Annotated[
        UploadFile, File(description="Classeur .xlsx ou CSV de prestations, 1 Mo au plus")
    ],
    s: TenantDb,
) -> ResultatImport:
    """Import de prestations (US-23, doc 04 flux 7), depuis un .xlsx ou un CSV (chemin
    « import-csv » du doc 04 conservé) : création ou mise à jour par désignation,
    rapport des lignes refusées."""
    # Lecture bornée : un octet de plus que la limite suffit à refuser le fichier.
    contenu = await fichier.read(TAILLE_MAX_OCTETS + 1)
    return await service.importer_csv(s, contenu)


router = APIRouter()
router.include_router(prestations)
router.include_router(catalogue)
