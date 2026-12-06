"""Routes authentifiées /me, /entreprise (et son logo), /consentements (``app_user`` + FORCE RLS).

Chaque route reçoit une session ouverte par ``get_tenant_db`` : le contexte tenant
(``app.entreprise_id`` / ``app.utilisateur_id``) provient exclusivement du JWT.
"""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Request, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.modules.m1_auth import service
from app.modules.m1_auth.constants import REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH
from app.modules.m1_auth.logo import TAILLE_MAX_OCTETS
from app.modules.m1_auth.schemas import (
    ClotureCompteRequest,
    ConsentementCreate,
    ConsentementOut,
    EntrepriseOut,
    EntrepriseUpdate,
    MeOut,
    MessageResponse,
    PreferencesUpdate,
    UtilisateurOut,
)

router = APIRouter(tags=["profil"])

Ctx = Annotated[TenantContext, Depends(get_tenant_context)]
TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]


@router.get("/me", response_model=MeOut)
async def me(ctx: Ctx, s: TenantDb) -> MeOut:
    return await service.get_me(s, ctx)


@router.patch("/me/preferences", response_model=UtilisateurOut)
async def patch_preferences(data: PreferencesUpdate, ctx: Ctx, s: TenantDb) -> UtilisateurOut:
    """Active ou désactive les notifications e-mail de fin de dictée (US-11)."""
    return await service.update_preferences(s, ctx, data)


@router.get(
    "/me/export",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}, "description": "Archive RGPD ZIP"}},
)
async def export_donnees(ctx: Ctx, s: TenantDb) -> Response:
    """Portabilité RGPD (US-46) : archive ZIP (donnees.json + CSV clients, catalogue, devis)."""
    nom, contenu = await service.exporter_donnees(s, ctx)
    return Response(
        contenu,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{nom}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/me/cloturer", response_model=MessageResponse)
async def cloturer_compte(
    data: ClotureCompteRequest,
    ctx: Ctx,
    s: TenantDb,
    response: Response,
    background: BackgroundTasks,
) -> MessageResponse:
    """Clôture et anonymisation RGPD du compte par son propriétaire (US-46).
    Purge les logos et audios sur S3 après validation de la transaction ; conserve les devis
    validés selon l'obligation comptable légale."""
    await service.cloturer_mon_compte(s, ctx, data)
    background.add_task(service.purger_fichiers_entreprise_s3, ctx.entreprise_id)
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=get_settings().REFRESH_COOKIE_SECURE,
        samesite="lax",
    )
    return MessageResponse(message="Votre compte a été clôturé et anonymisé.")


@router.patch("/entreprise", response_model=EntrepriseOut)
async def patch_entreprise(data: EntrepriseUpdate, ctx: Ctx, s: TenantDb) -> EntrepriseOut:
    return await service.update_entreprise(s, ctx, data)


@router.put("/entreprise/logo", response_model=EntrepriseOut)
async def put_logo(
    fichier: Annotated[UploadFile, File(description="Logo PNG ou JPG, 2 Mo au plus")],
    ctx: Ctx,
    s: TenantDb,
) -> EntrepriseOut:
    """Dépose ou remplace le logo (US-04, propriétaire). Le fichier est reconnu à son
    contenu, réduit à 1200 px et réencodé sans métadonnées (DEC-034)."""
    # Lecture bornée : un octet de plus que la limite suffit à refuser le fichier.
    contenu = await fichier.read(TAILLE_MAX_OCTETS + 1)
    return await service.deposer_logo(s, ctx, contenu)


@router.get(
    "/entreprise/logo",
    response_class=Response,
    responses={
        200: {"content": {"image/png": {}, "image/jpeg": {}}, "description": "Logo"},
        404: {"description": "Aucun logo"},
    },
)
async def get_logo(ctx: Ctx, s: TenantDb) -> Response:
    """Sert le logo de l'entreprise du jeton : le bucket est privé, aucune URL n'est exposée."""
    logo = await service.logo_courant(s, ctx)
    return Response(
        logo.contenu,
        media_type=logo.type_mime,
        headers={"Cache-Control": "private, no-cache", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/entreprise/logo", response_model=EntrepriseOut)
async def delete_logo(ctx: Ctx, s: TenantDb) -> EntrepriseOut:
    """Retire le logo du profil (les devis déjà validés gardent le leur, RG_05)."""
    return await service.retirer_logo(s, ctx)


@router.get("/consentements", response_model=list[ConsentementOut])
async def get_consentements(ctx: Ctx, s: TenantDb) -> list[ConsentementOut]:
    rows = await service.lister_consentements(s, ctx)
    return [ConsentementOut.model_validate(r) for r in rows]


@router.post(
    "/consentements/TRAITEMENT_VOCAL_IA/retrait",
    response_model=list[ConsentementOut],
    responses={409: {"description": "Aucun consentement à la dictée en cours"}},
)
async def retirer_consentement_dictee(ctx: Ctx, s: TenantDb) -> list[ConsentementOut]:
    """Retire le consentement à la dictée (RGPD art. 7.3) ; renvoie la liste à jour."""
    rows = await service.retirer_consentement_dictee(s, ctx)
    return [ConsentementOut.model_validate(r) for r in rows]


@router.post("/consentements", response_model=ConsentementOut, status_code=status.HTTP_201_CREATED)
async def post_consentement(
    data: ConsentementCreate, request: Request, ctx: Ctx, s: TenantDb
) -> ConsentementOut:
    row = await service.enregistrer_consentement(
        s,
        ctx,
        data,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return ConsentementOut.model_validate(row)
