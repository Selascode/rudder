"""Routes authentifiées /me, /entreprise (et son logo), /consentements (``app_user`` + FORCE RLS).

Chaque route reçoit une session ouverte par ``get_tenant_db`` : le contexte tenant
(``app.entreprise_id`` / ``app.utilisateur_id``) provient exclusivement du JWT.
"""

from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import TenantContext, get_tenant_context, get_tenant_db
from app.core.sirene import (
    SireneIndisponible,
    SireneIntrouvable,
    SireneInvalide,
    rechercher_siret,
)
from app.modules.m1_auth import service
from app.modules.m1_auth.constants import REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH
from app.modules.m1_auth.logo import TAILLE_MAX_OCTETS
from app.modules.m1_auth.schemas import (
    ClotureCompteRequest,
    ConsentementCreate,
    ConsentementOut,
    EntrepriseOut,
    EntrepriseUpdate,
    InfoSireneOut,
    MeOut,
    MessageResponse,
    PreferencesUpdate,
    RelancesConfigOut,
    RelancesConfigUpdate,
    ScanAttestationOut,
    ScanRibOut,
    UtilisateurOut,
)
from app.modules.m2_ia import contrat as m2
from app.modules.m2_ia.fournisseurs.base import FournisseurIndisponible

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


@router.get("/entreprise/relances", response_model=RelancesConfigOut)
async def get_relances_entreprise(ctx: Ctx, s: TenantDb) -> RelancesConfigOut:
    return await service.get_relances_config(s, ctx)


@router.patch("/entreprise/relances", response_model=RelancesConfigOut)
async def patch_relances_entreprise(
    data: RelancesConfigUpdate, ctx: Ctx, s: TenantDb
) -> RelancesConfigOut:
    return await service.update_relances_config(s, ctx, data)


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


@router.post("/entreprise/scan-attestation", response_model=ScanAttestationOut)
async def scan_attestation(
    fichier: Annotated[
        UploadFile, File(description="Attestation décennale PNG, JPG ou PDF (5 Mo max)")
    ],
    ctx: Ctx,
) -> ScanAttestationOut:
    """Extrait les champs d'une attestation décennale (E04). Ne modifie pas l'entreprise (RG_01)
    et ne stocke pas le fichier (RGPD)."""
    _ = ctx
    contenu = await fichier.read(m2.TAILLE_MAX_DOCUMENT + 1)
    try:
        res = await m2.analyser_attestation(contenu)
    except m2.DocumentTropLourd as exc:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, str(exc)) from None
    except (m2.DocumentFormatRefuse, m2.DocumentIllisible) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    except FournisseurIndisponible as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    return ScanAttestationOut(
        decennale_assureur=res.decennale_assureur,
        decennale_assureur_adresse=res.decennale_assureur_adresse,
        decennale_numero=res.decennale_numero,
        decennale_zone=res.decennale_zone,
        decennale_date_validite=res.decennale_date_validite,
        source=res.source,
    )


@router.post("/entreprise/scan-rib", response_model=ScanRibOut)
async def scan_rib(
    fichier: Annotated[UploadFile, File(description="RIB PNG, JPG ou PDF (5 Mo max)")],
    ctx: Ctx,
) -> ScanRibOut:
    """Extrait l'IBAN d'un RIB et le vérifie en mod 97 (E05). Ne modifie pas l'entreprise (RG_01)
    et ne stocke pas le fichier (RGPD)."""
    _ = ctx
    contenu = await fichier.read(m2.TAILLE_MAX_DOCUMENT + 1)
    try:
        res = await m2.analyser_rib(contenu)
    except m2.DocumentTropLourd as exc:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, str(exc)) from None
    except (m2.DocumentFormatRefuse, m2.DocumentIllisible) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    except FournisseurIndisponible as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    return ScanRibOut(iban_rib=res.iban_rib, iban_valide=res.iban_valide, source=res.source)


@router.get("/entreprise/sirene/{siret}", response_model=InfoSireneOut)
async def rechercher_entreprise_sirene(siret: str, ctx: Ctx) -> InfoSireneOut:
    """E03 : consulte l'Annuaire officiel des Entreprises (INSEE Sirene) pour préremplir."""
    _ = ctx
    try:
        info = await rechercher_siret(siret)
    except SireneInvalide as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except SireneIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except SireneIndisponible as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    return InfoSireneOut(
        siret=info.siret,
        siren=info.siren,
        nom_commercial=info.nom_commercial,
        forme_juridique=info.forme_juridique,
        code_ape=info.code_ape,
        adresse_siege=info.adresse_siege,
        actif=info.actif,
    )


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
