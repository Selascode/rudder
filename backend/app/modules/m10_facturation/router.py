"""Routes /factures (rôle app_user + FORCE RLS)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.core.mail import EmailSender, get_email_sender
from app.modules.m10_facturation import service
from app.modules.m10_facturation.pdp import PdpClient, get_pdp_client
from app.modules.m10_facturation.schemas import (
    CompteursFactures,
    FactureCreate,
    FactureDepuisDevisCreate,
    FactureDetail,
    FactureEnvoyerIn,
    FactureResume,
    FactureUpdate,
    LigneFactureCreate,
    LigneFactureUpdate,
    ReglementCreate,
    StatutFacture,
    TypeFacture,
)

router = APIRouter(prefix="/factures", tags=["factures"])

TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]
Ctx = Annotated[TenantContext, Depends(get_tenant_context)]
Sender = Annotated[EmailSender, Depends(get_email_sender)]
Pdp = Annotated[PdpClient, Depends(get_pdp_client)]


@router.get("", response_model=list[FactureResume])
async def lister_factures(
    s: TenantDb,
    q: Annotated[str | None, Query(max_length=100)] = None,
    statut: StatutFacture | None = None,
    type_facture: TypeFacture | None = None,
    client_id: UUID | None = None,
    decalage: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> list[FactureResume]:
    return await service.lister(
        s, q=q, statut=statut, type_facture=type_facture, client_id=client_id, decalage=decalage
    )


@router.get("/compteurs", response_model=CompteursFactures)
async def compteurs_factures(s: TenantDb) -> CompteursFactures:
    return await service.compteurs(s)


@router.post("", response_model=FactureDetail, status_code=status.HTTP_201_CREATED)
async def creer_facture(data: FactureCreate, s: TenantDb) -> FactureDetail:
    return await service.creer(s, data)


@router.post(
    "/depuis-devis/{devis_id}", response_model=FactureDetail, status_code=status.HTTP_201_CREATED
)
async def creer_depuis_devis(
    devis_id: UUID, s: TenantDb, data: FactureDepuisDevisCreate | None = None
) -> FactureDetail:
    return await service.creer_depuis_devis(s, devis_id, data or FactureDepuisDevisCreate())


@router.get("/{facture_id}", response_model=FactureDetail)
async def lire_facture(facture_id: UUID, s: TenantDb) -> FactureDetail:
    return await service.lire(s, facture_id)


@router.patch("/{facture_id}", response_model=FactureDetail)
async def modifier_facture(
    facture_id: UUID, data: FactureUpdate, s: TenantDb
) -> FactureDetail:
    return await service.modifier(s, facture_id, data)


@router.delete("/{facture_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_facture(facture_id: UUID, s: TenantDb) -> Response:
    await service.supprimer(s, facture_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{facture_id}/lignes", response_model=FactureDetail, status_code=status.HTTP_201_CREATED
)
async def ajouter_ligne(
    facture_id: UUID, data: LigneFactureCreate, s: TenantDb
) -> FactureDetail:
    return await service.ajouter_ligne(s, facture_id, data)


@router.patch("/{facture_id}/lignes/{ligne_id}", response_model=FactureDetail)
async def modifier_ligne(
    facture_id: UUID, ligne_id: UUID, data: LigneFactureUpdate, s: TenantDb
) -> FactureDetail:
    return await service.modifier_ligne(s, facture_id, ligne_id, data)


@router.delete("/{facture_id}/lignes/{ligne_id}", response_model=FactureDetail)
async def supprimer_ligne(facture_id: UUID, ligne_id: UUID, s: TenantDb) -> FactureDetail:
    return await service.supprimer_ligne(s, facture_id, ligne_id)


@router.post("/{facture_id}/emettre", response_model=FactureDetail)
async def emettre_facture(facture_id: UUID, ctx: Ctx, s: TenantDb) -> FactureDetail:
    return await service.emettre(s, ctx, facture_id)


@router.post("/{facture_id}/envoyer", response_model=FactureDetail)
async def envoyer_facture(
    facture_id: UUID,
    ctx: Ctx,
    s: TenantDb,
    sender: Sender,
    data: FactureEnvoyerIn | None = None,
) -> FactureDetail:
    return await service.envoyer(s, ctx, facture_id, data or FactureEnvoyerIn(), sender)


@router.post("/{facture_id}/reglements", response_model=FactureDetail)
async def enregistrer_reglement(
    facture_id: UUID, data: ReglementCreate, s: TenantDb
) -> FactureDetail:
    return await service.enregistrer_reglement(s, facture_id, data)


@router.post(
    "/{facture_id}/avoir", response_model=FactureDetail, status_code=status.HTTP_201_CREATED
)
async def creer_avoir(facture_id: UUID, s: TenantDb) -> FactureDetail:
    return await service.creer_avoir(s, facture_id)


@router.get(
    "/{facture_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "PDF Factur-X"}},
)
async def pdf_facture(facture_id: UUID, ctx: Ctx, s: TenantDb) -> Response:
    nom, pdf = await service.pdf_facture(s, ctx, facture_id)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{nom}"',
            "Cache-Control": "private, no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/{facture_id}/xml",
    response_class=Response,
    responses={200: {"content": {"text/xml": {}}, "description": "XML Factur-X CII EN 16931"}},
)
async def xml_facture(facture_id: UUID, ctx: Ctx, s: TenantDb) -> Response:
    nom, xml = await service.xml_facture(s, ctx, facture_id)
    return Response(
        xml,
        media_type="text/xml; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{nom}"',
            "Cache-Control": "private, no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{facture_id}/transmettre-pdp", response_model=FactureDetail)
async def transmettre_pdp(
    facture_id: UUID, ctx: Ctx, s: TenantDb, pdp: Pdp
) -> FactureDetail:
    return await service.transmettre_pdp(s, ctx, facture_id, pdp)


@router.post("/{facture_id}/synchroniser-pdp", response_model=FactureDetail)
async def synchroniser_pdp(facture_id: UUID, s: TenantDb, pdp: Pdp) -> FactureDetail:
    return await service.synchroniser_pdp(s, facture_id, pdp)
