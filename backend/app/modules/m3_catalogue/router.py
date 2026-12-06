"""Routes /prestations et /catalogue (rôle app_user + FORCE RLS, contexte tenant issu du JWT)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.modules.m3_catalogue import service
from app.modules.m3_catalogue.import_csv import TAILLE_MAX_OCTETS, modele_csv
from app.modules.m3_catalogue.import_pdf import TAILLE_MAX_PDF_OCTETS
from app.modules.m3_catalogue.metiers import Metier, MetierCatalogue
from app.modules.m3_catalogue.schemas import (
    ApercuImportPdf,
    CatalogueMetierResume,
    CompteursCatalogue,
    PrestationCreate,
    PrestationOut,
    PrestationUpdate,
    ResultatCatalogueMetier,
    ResultatImport,
    ValidationImportPdf,
)

prestations = APIRouter(prefix="/prestations", tags=["catalogue"])
catalogue = APIRouter(prefix="/catalogue", tags=["catalogue"])

TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]
Connecte = Annotated[TenantContext, Depends(get_tenant_context)]


@prestations.get("", response_model=list[PrestationOut])
async def lister_prestations(
    s: TenantDb,
    q: Annotated[
        str | None, Query(max_length=100, description="Contient (désignation ou alias vocal)")
    ] = None,
    inclure_inactives: bool = False,
    actif: Annotated[
        bool | None,
        Query(description="Filtre exact (prioritaire sur inclure_inactives) : false = désactivées"),
    ] = None,
    metier: Annotated[
        Metier | None,
        Query(description="Filtre par métier (US-26)"),
    ] = None,
    decalage: Annotated[
        int, Query(ge=0, le=100_000, description="Prestations à sauter (page suivante)")
    ] = 0,
) -> list[PrestationOut]:
    """Prestations de l'entreprise, triées par désignation (200 au plus par page)."""
    return await service.lister(
        s,
        q=q,
        inclure_inactives=inclure_inactives,
        actif=actif,
        metier=metier,
        decalage=decalage,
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


@catalogue.get("/compteurs", response_model=CompteursCatalogue)
async def compter_catalogue(s: TenantDb) -> CompteursCatalogue:
    """Comptages exacts des prestations actives et par métier, sans plafond à 200 (E16)."""
    return await service.compter_catalogue(s)


@catalogue.get("/metiers", response_model=list[CatalogueMetierResume])
async def lister_metiers(_: Connecte) -> list[CatalogueMetierResume]:
    """Catalogues de départ disponibles par métier BTP (US-26, sans aucun prix inventé)."""
    return service.lister_metiers()


@catalogue.post("/metiers/{code}", response_model=ResultatCatalogueMetier)
async def charger_catalogue_metier(
    code: MetierCatalogue, s: TenantDb
) -> ResultatCatalogueMetier:
    """Charge un catalogue de départ par métier dans le catalogue de l'entreprise (US-26).

    Idempotent : ne modifie jamais les prestations déjà présentes ; chaque nouvelle prestation
    est créée sans prix (`prix_a_confirmer = true`, RG_02).
    """
    return await service.charger_catalogue_metier(s, code)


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


@catalogue.post("/import-pdf/analyser", response_model=ApercuImportPdf)
async def analyser_import_pdf(
    fichier: Annotated[
        UploadFile, File(description="Grille tarifaire au format PDF, 5 Mo et 30 pages au plus")
    ],
    _: Connecte,
) -> ApercuImportPdf:
    """US-28 étape 1 : extrait des propositions de tarifs depuis un PDF sans rien enregistrer.

    L'artisan vérifie ensuite chaque ligne avant de confirmer sur `/catalogue/import-pdf/valider`
    (« Rudder lit les prix, vous validez », RG_01, RG_02).
    """
    contenu = await fichier.read(TAILLE_MAX_PDF_OCTETS + 1)
    return service.analyser_import_pdf(contenu)


@catalogue.post("/import-pdf/valider", response_model=ResultatImport)
async def valider_import_pdf(data: ValidationImportPdf, s: TenantDb) -> ResultatImport:
    """US-28 étape 2 : enregistre dans le catalogue les prestations vérifiées par l'artisan."""
    return await service.valider_import_pdf(s, data)


router = APIRouter()
router.include_router(prestations)
router.include_router(catalogue)
