"""Routes publiques /auth/* (rôle ``auth_user``, fonctions SQL uniquement)."""

from typing import Annotated, Literal, TypedDict

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Request, Response, status

from app.core.config import get_settings
from app.core.mail import (
    EmailSender,
    get_email_sender,
    reinitialisation_mdp_email,
    send_safely,
    verification_email,
)
from app.modules.m1_auth import service
from app.modules.m1_auth.constants import REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH
from app.modules.m1_auth.schemas import (
    AcceptInviteRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenResponse,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])

Sender = Annotated[EmailSender, Depends(get_email_sender)]
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)]


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


class _CookieAttributes(TypedDict):
    path: str
    httponly: bool
    secure: bool
    samesite: Literal["lax", "strict", "none"]


def _cookie_attributes() -> _CookieAttributes:
    """Attributs communs à la pose et à la suppression du cookie de refresh.

    SameSite=Lax par défaut : le cookie n'est pas envoyé sur les POST cross-site (refresh/logout
    protégés du CSRF), tout en restant compatible avec une navigation entrante vers la PWA.
    `Secure` et `SameSite` sont pilotés par REFRESH_COOKIE_SECURE / REFRESH_COOKIE_SAMESITE
    (`none` uniquement si nécessaire avec HTTPS et Capacitor sans CapacitorHttp).
    """
    return {
        "path": REFRESH_COOKIE_PATH,
        "httponly": True,  # inaccessible au JavaScript (XSS)
        "secure": get_settings().REFRESH_COOKIE_SECURE,
        "samesite": get_settings().REFRESH_COOKIE_SAMESITE,
    }


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=get_settings().JWT_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        **_cookie_attributes(),
    )


def _token_response(
    response: Response, access: str, expires_in: int, refresh: str
) -> TokenResponse:
    _set_refresh_cookie(response, refresh)
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=access, expires_in=expires_in)


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=MessageResponse)
async def register(
    data: RegisterRequest, request: Request, background: BackgroundTasks, sender: Sender
) -> MessageResponse:
    raw_token = await service.register(
        data, ip=_client_ip(request), user_agent=request.headers.get("user-agent")
    )
    background.add_task(send_safely, sender, verification_email(data.email, raw_token))
    return MessageResponse(
        message="Compte créé. Vérifiez votre boîte mail pour activer votre compte."
    )


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(data: VerifyEmailRequest) -> MessageResponse:
    await service.verify_email(data.token)
    return MessageResponse(message="Adresse email vérifiée. Vous pouvez vous connecter.")


@router.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest, request: Request, response: Response) -> TokenResponse:
    access, expires_in, refresh = await service.login(data, ip=_client_ip(request))
    return _token_response(response, access, expires_in, refresh)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(response: Response, refresh_cookie: RefreshCookie = None) -> TokenResponse:
    access, expires_in, new_refresh = await service.refresh(refresh_cookie)
    return _token_response(response, access, expires_in, new_refresh)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(refresh_cookie: RefreshCookie = None) -> Response:
    await service.logout(refresh_cookie)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(REFRESH_COOKIE_NAME, **_cookie_attributes())
    return response


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(
    data: ResendVerificationRequest, background: BackgroundTasks, sender: Sender
) -> MessageResponse:
    raw_token = await service.resend_verification(data.email)
    if raw_token is not None:
        background.add_task(send_safely, sender, verification_email(data.email, raw_token))
    # Réponse strictement identique quel que soit l'état du compte (anti-énumération).
    return MessageResponse(
        message="Si un compte en attente de vérification existe pour cet email, "
        "un nouveau lien a été envoyé."
    )


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    data: ForgotPasswordRequest, background: BackgroundTasks, sender: Sender
) -> MessageResponse:
    raw_token = await service.forgot_password(data.email)
    if raw_token is not None:
        background.add_task(send_safely, sender, reinitialisation_mdp_email(data.email, raw_token))
    # Réponse strictement identique que le compte existe ou non (anti-énumération).
    return MessageResponse(
        message="Si un compte existe pour cet email, un lien de réinitialisation a été envoyé."
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(data: ResetPasswordRequest) -> MessageResponse:
    await service.reset_password(data.token, data.nouveau_mot_de_passe)
    return MessageResponse(message="Mot de passe mis à jour. Vous pouvez vous connecter.")


@router.post("/accepter-invitation", response_model=MessageResponse)
async def accepter_invitation(data: AcceptInviteRequest, request: Request) -> MessageResponse:
    await service.accepter_invitation(
        data, ip=_client_ip(request), user_agent=request.headers.get("user-agent")
    )
    return MessageResponse(message="Invitation acceptée. Vous pouvez vous connecter.")
