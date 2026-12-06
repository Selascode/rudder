"""Routes /devis (rôle app_user + FORCE RLS, contexte tenant issu du JWT).

Chaque modification renvoie le devis complet, totaux recalculés par le serveur (RG_03).
Le PDF est généré par m6_documents juste après la validation (DEC-035) ; le passage en
ENVOYE (PDF obligatoire) appartient aussi à m6_documents.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.modules.m5_devis import service
from app.modules.m5_devis.schemas import (
    CompteursDevis,
    DevisCreate,
    DevisDetail,
    DevisResume,
    DevisUpdate,
    DupliquerIn,
    LigneCreate,
    LigneUpdate,
    MotifRefusIn,
    Statut,
)
from app.modules.m6_documents import contrat as m6

router = APIRouter(prefix="/devis", tags=["devis"])

TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]
Ctx = Annotated[TenantContext, Depends(get_tenant_context)]


@router.get("", response_model=list[DevisResume])
async def lister_devis(
    s: TenantDb,
    q: Annotated[
        str | None,
        Query(max_length=100, description="Numéro, client ou objet (contient, casse ignorée)"),
    ] = None,
    statut: Statut | None = None,
    client_id: UUID | None = None,
    archives: Annotated[
        bool, Query(description="true : devis archivés seulement ; false : non archivés")
    ] = False,
    decalage: Annotated[
        int, Query(ge=0, le=100_000, description="Devis à sauter (page suivante)")
    ] = 0,
) -> list[DevisResume]:
    """Dernière version de chaque dossier, la plus récente d'abord (200 au plus par page)."""
    return await service.lister(
        s, q=q, statut=statut, client_id=client_id, archives=archives, decalage=decalage
    )


# Déclarée avant /devis/{devis_id} : « compteurs » n'est pas un identifiant.
@router.get("/compteurs", response_model=CompteursDevis)
async def compteurs_devis(s: TenantDb) -> CompteursDevis:
    """Devis à valider et prix à renseigner (accueil E07)."""
    return await service.compteurs(s)


@router.post("", response_model=DevisDetail, status_code=status.HTTP_201_CREATED)
async def creer_devis(data: DevisCreate, s: TenantDb) -> DevisDetail:
    return await service.creer(s, data)


@router.get("/{devis_id}", response_model=DevisDetail)
async def lire_devis(devis_id: UUID, s: TenantDb) -> DevisDetail:
    return await service.lire(s, devis_id)


@router.patch("/{devis_id}", response_model=DevisDetail)
async def modifier_devis(devis_id: UUID, data: DevisUpdate, s: TenantDb) -> DevisDetail:
    return await service.modifier(s, devis_id, data)


@router.delete("/{devis_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_devis(devis_id: UUID, s: TenantDb) -> Response:
    await service.supprimer(s, devis_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----- Lignes ---------------------------------------------------------------


@router.post("/{devis_id}/lignes", response_model=DevisDetail, status_code=status.HTTP_201_CREATED)
async def ajouter_ligne(devis_id: UUID, data: LigneCreate, s: TenantDb) -> DevisDetail:
    return await service.ajouter_ligne(s, devis_id, data)


@router.patch("/{devis_id}/lignes/{ligne_id}", response_model=DevisDetail)
async def modifier_ligne(
    devis_id: UUID, ligne_id: UUID, data: LigneUpdate, s: TenantDb
) -> DevisDetail:
    return await service.modifier_ligne(s, devis_id, ligne_id, data)


@router.delete("/{devis_id}/lignes/{ligne_id}", response_model=DevisDetail)
async def supprimer_ligne(devis_id: UUID, ligne_id: UUID, s: TenantDb) -> DevisDetail:
    return await service.supprimer_ligne(s, devis_id, ligne_id)


@router.post("/{devis_id}/lignes/{ligne_id}/catalogue", response_model=DevisDetail)
async def ajouter_ligne_au_catalogue(devis_id: UUID, ligne_id: UUID, s: TenantDb) -> DevisDetail:
    """US-17 : crée la prestation correspondante dans le catalogue et y rattache la ligne."""
    return await service.ajouter_au_catalogue(s, devis_id, ligne_id)


# ----- Cycle de vie ---------------------------------------------------------


@router.post("/{devis_id}/soumettre", response_model=DevisDetail)
async def soumettre_devis(devis_id: UUID, s: TenantDb) -> DevisDetail:
    return await service.soumettre(s, devis_id)


@router.post("/{devis_id}/brouillon", response_model=DevisDetail)
async def remettre_en_brouillon(devis_id: UUID, s: TenantDb) -> DevisDetail:
    return await service.remettre_en_brouillon(s, devis_id)


@router.post("/{devis_id}/valider", response_model=DevisDetail)
async def valider_devis(devis_id: UUID, ctx: Ctx, s: TenantDb) -> DevisDetail:
    """Validation explicite par l'artisan (RG_01) : numéro sans trou, devis figé, puis PDF
    figé (US-29). Un échec du PDF n'annule pas la validation : il sera produit à la demande."""
    devis = await service.valider(s, devis_id)
    await m6.generer_apres_validation(s, ctx, devis_id)
    return devis


@router.post(
    "/{devis_id}/nouvelle-version",
    response_model=DevisDetail,
    status_code=status.HTTP_201_CREATED,
)
async def nouvelle_version(devis_id: UUID, s: TenantDb) -> DevisDetail:
    return await service.nouvelle_version(s, devis_id)


@router.post(
    "/{devis_id}/dupliquer", response_model=DevisDetail, status_code=status.HTTP_201_CREATED
)
async def dupliquer_devis(
    devis_id: UUID, s: TenantDb, data: DupliquerIn | None = None
) -> DevisDetail:
    return await service.dupliquer(s, devis_id, data or DupliquerIn())


@router.post("/{devis_id}/accepter", response_model=DevisDetail)
async def accepter_devis(devis_id: UUID, s: TenantDb) -> DevisDetail:
    return await service.accepter(s, devis_id)


@router.post("/{devis_id}/refuser", response_model=DevisDetail)
async def refuser_devis(
    devis_id: UUID, s: TenantDb, data: MotifRefusIn | None = None
) -> DevisDetail:
    return await service.refuser(
        s, devis_id, motif_refus=data.motif_refus if data is not None else None
    )


@router.patch("/{devis_id}/motif-refus", response_model=DevisDetail)
async def modifier_motif_refus(
    devis_id: UUID, data: MotifRefusIn, s: TenantDb
) -> DevisDetail:
    """Enregistre ou modifie le motif de refus indiqué par le client (US-32, E15 bis)."""
    return await service.definir_motif_refus(s, devis_id, data.motif_refus)


@router.post("/{devis_id}/oublis/{oubli_id}/ajouter", response_model=DevisDetail)
async def ajouter_oubli(devis_id: UUID, oubli_id: str, s: TenantDb) -> DevisDetail:
    """Ajoute une suggestion d'oubli IA comme ligne réelle du devis (US-21, RG_02)."""
    return await service.ajouter_oubli(s, devis_id, oubli_id)


@router.delete("/{devis_id}/oublis/{oubli_id}", response_model=DevisDetail)
async def ignorer_oubli(devis_id: UUID, oubli_id: str, s: TenantDb) -> DevisDetail:
    """Ignore et retire une suggestion d'oubli IA du devis (US-21)."""
    return await service.ignorer_oubli(s, devis_id, oubli_id)


@router.post("/{devis_id}/archiver", response_model=DevisDetail)
async def archiver_devis(devis_id: UUID, s: TenantDb) -> DevisDetail:
    return await service.archiver(s, devis_id)
