"""Routes du module m6_documents.

* Authentifiées (app_user + FORCE RLS) : PDF et aperçu d'un devis validé, envoi.
* Publique (auth_user) : `/public/devis/{jeton}`, le PDF figé en lecture seule, sans aucune
  autre donnée de l'entreprise (US-32).
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import TenantContext, get_auth_db, get_tenant_context, get_tenant_db
from app.core.mail import EmailSender, get_email_sender
from app.modules.m6_documents import service
from app.modules.m6_documents.schemas import (
    CopieAccepteeIn,
    CopieAccepteeOut,
    DevisPublicInfoOut,
    EnvoiIn,
    EnvoiOut,
    EnvoiPrerempli,
    ReponseClientPubliqueIn,
    ReponseClientPubliqueOut,
)

Ctx = Annotated[TenantContext, Depends(get_tenant_context)]
TenantDb = Annotated[AsyncSession, Depends(get_tenant_db)]
AuthDb = Annotated[AsyncSession, Depends(get_auth_db)]
Sender = Annotated[EmailSender, Depends(get_email_sender)]

_PDF: dict[int | str, dict[str, Any]] = {
    200: {"content": {"application/pdf": {}}, "description": "PDF du devis"}
}
# Aperçu servi à une iframe `sandbox` : aucun script, aucune ressource hors data:.
_CSP_APERCU = "default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'"

documents = APIRouter(prefix="/devis", tags=["documents"])
public = APIRouter(prefix="/public", tags=["public"])


def _reponse_pdf(nom: str, pdf: bytes, *, cache: str) -> Response:
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{nom}"',
            "Cache-Control": cache,
            "X-Content-Type-Options": "nosniff",
        },
    )


@documents.get("/{devis_id}/pdf", response_class=Response, responses=_PDF)
async def pdf_devis(devis_id: UUID, ctx: Ctx, s: TenantDb) -> Response:
    """PDF figé du devis validé (US-29), généré à la première demande s'il manque."""
    nom, pdf = await service.pdf_du_devis(s, ctx, devis_id)
    return _reponse_pdf(nom, pdf, cache="private, no-cache")


@documents.get(
    "/{devis_id}/apercu",
    response_class=Response,
    responses={200: {"content": {"text/html": {}}, "description": "Aperçu HTML (E12)"}},
)
async def apercu_devis(devis_id: UUID, s: TenantDb) -> Response:
    """Aperçu E12 : HTML du même gabarit que le PDF, à afficher dans une iframe isolée."""
    html = await service.apercu_html(s, devis_id)
    return Response(
        html,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Security-Policy": _CSP_APERCU,
            "Cache-Control": "private, no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


@documents.get("/{devis_id}/envoi", response_model=EnvoiPrerempli)
async def envoi_prerempli(devis_id: UUID, s: TenantDb) -> EnvoiPrerempli:
    """E13 : valeurs proposées avant l'envoi ; rien n'est envoyé ni tracé."""
    return await service.envoi_prerempli(s, devis_id)


@documents.post(
    "/{devis_id}/envoyer",
    response_model=EnvoiOut,
    responses={502: {"description": "L'email n'est pas parti (envoi tracé en échec)"}},
)
async def envoyer_devis(
    devis_id: UUID, data: EnvoiIn, ctx: Ctx, s: TenantDb, sender: Sender
) -> EnvoiOut | JSONResponse:
    """Envoi décidé par l'artisan (RG_01, US-32) : lien public, trace, email, ENVOYE."""
    resultat = await service.envoyer(s, ctx, devis_id, data, sender)
    if resultat.envoi is None:
        # Réponse sans exception : la transaction est validée et l'échec reste tracé.
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY, content={"detail": resultat.echec}
        )
    return resultat.envoi


@documents.post("/{devis_id}/copie-acceptee", response_model=CopieAccepteeOut)
async def envoyer_copie_acceptee(
    devis_id: UUID,
    ctx: Ctx,
    s: TenantDb,
    sender: Sender,
    data: CopieAccepteeIn | None = None,
) -> CopieAccepteeOut:
    """E15 : envoie par e-mail la copie PDF confirmée d'un devis accepté (horodatée)."""
    return await service.envoyer_copie_acceptee(
        s, ctx, devis_id, data or CopieAccepteeIn(), sender
    )


@public.get("/devis/{jeton}", response_class=Response, responses=_PDF)
async def devis_public(jeton: str, s: AuthDb) -> Response:
    """Lien public du client final : PDF figé en lecture seule, ni index ni cache."""
    nom, pdf = await service.consulter_public(s, jeton)
    reponse = _reponse_pdf(nom, pdf, cache="no-store")
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["Referrer-Policy"] = "no-referrer"
    return reponse


@public.get("/devis/{jeton}/info", response_model=DevisPublicInfoOut)
async def info_devis_public(jeton: str, s: AuthDb) -> DevisPublicInfoOut:
    """Infos publiques d'un devis pour la page de réponse client (US-32)."""
    return await service.info_public(s, jeton)


@public.post("/devis/{jeton}/reponse", response_model=ReponseClientPubliqueOut)
async def repondre_devis_public(
    jeton: str, data: ReponseClientPubliqueIn, s: AuthDb
) -> ReponseClientPubliqueOut:
    """Décision du client final (ACCEPTE / REFUSE + motif) depuis son lien public (US-32)."""
    return await service.repondre_public(s, jeton, data)


router = APIRouter()
router.include_router(documents)
router.include_router(public)
