from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse

from app.api.deps import (
    REFRESH_COOKIE,
    AppSettings,
    CurrentUser,
    DbSession,
    clear_session_cookies,
    require_csrf,
    set_session_cookies,
)
from app.core.email import EmailSender, get_email_sender
from app.core.logging import get_logger
from app.core.rate_limit import RateLimiter, get_rate_limiter
from app.models.enums import OAuthProvider
from app.schemas.auth import (
    EmailIn,
    LoginIn,
    MessageOut,
    OAuthProvidersOut,
    ResetPasswordIn,
    SessionOut,
    TokenIn,
)
from app.schemas.identity import RegisterIn, UserOut
from app.services import auth as svc
from app.services import oauth

router = APIRouter(prefix="/auth", tags=["auth"])
log = get_logger(__name__)

Sender = Annotated[EmailSender, Depends(get_email_sender)]
Limiter = Annotated[RateLimiter, Depends(get_rate_limiter)]

INVALID_LINK = HTTPException(
    status_code=status.HTTP_400_BAD_REQUEST,
    detail="Link inválido ou expirado. Peça um novo.",
)


@router.post("/register", status_code=status.HTTP_202_ACCEPTED, response_model=MessageOut)
def register(data: RegisterIn, db: DbSession, settings: AppSettings, sender: Sender) -> MessageOut:
    svc.register(
        db,
        email=data.email,
        password=data.password,
        full_name=data.full_name,
        sender=sender,
        settings=settings,
    )
    return MessageOut(
        message="Enviamos um e-mail para você. Abra o link para confirmar seu endereço."
    )


@router.post(
    "/login",
    response_model=SessionOut,
    responses={401: {"description": "Credenciais inválidas"}, 429: {"description": "Bloqueado"}},
)
def login(
    data: LoginIn,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    limiter: Limiter,
) -> SessionOut:
    try:
        user = svc.authenticate(
            db,
            email=data.email,
            password=data.password,
            ip=request.client.host if request.client else None,
            limiter=limiter,
            settings=settings,
        )
    except svc.TooManyAttemptsError:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas. Tente novamente em alguns minutos.",
        ) from None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="E-mail ou senha incorretos."
        )
    tokens = svc.start_session(db, user, settings)
    set_session_cookies(
        response, access=tokens.access, refresh=tokens.refresh, csrf=tokens.csrf, settings=settings
    )
    return SessionOut(user=UserOut.model_validate(user))


@router.post("/refresh", response_model=MessageOut, responses={401: {"description": "Expirada"}})
def refresh(
    request: Request, response: Response, db: DbSession, settings: AppSettings
) -> MessageOut | JSONResponse:
    token = request.cookies.get(REFRESH_COOKIE)
    tokens = svc.rotate_session(db, token, settings) if token else None
    if tokens is None:
        # Resposta (e não exceção): a transação é confirmada, então revogações por reuso
        # de token persistem, e os cookies vencidos são apagados no navegador.
        expired = JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Sua sessão expirou. Entre novamente."},
        )
        clear_session_cookies(expired, settings)
        return expired
    set_session_cookies(
        response, access=tokens.access, refresh=tokens.refresh, csrf=tokens.csrf, settings=settings
    )
    return MessageOut(message="Sessão renovada.")


@router.post("/logout", response_model=MessageOut, dependencies=[Depends(require_csrf)])
def logout(
    request: Request, response: Response, db: DbSession, settings: AppSettings
) -> MessageOut:
    svc.end_session(db, request.cookies.get(REFRESH_COOKIE))
    clear_session_cookies(response, settings)
    return MessageOut(message="Você saiu da sua conta.")


@router.post("/verify-email", response_model=MessageOut)
def verify_email(data: TokenIn, db: DbSession) -> MessageOut:
    if not svc.verify_email(db, data.token):
        raise INVALID_LINK
    return MessageOut(message="E-mail confirmado.")


@router.post(
    "/resend-verification",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=MessageOut,
    dependencies=[Depends(require_csrf)],
)
def resend_verification(
    user: CurrentUser, db: DbSession, settings: AppSettings, sender: Sender
) -> MessageOut:
    svc.send_verification(db, user, sender=sender, settings=settings)
    return MessageOut(message="Se o e-mail ainda não foi confirmado, enviamos um novo link.")


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED, response_model=MessageOut)
def forgot_password(
    data: EmailIn, db: DbSession, settings: AppSettings, sender: Sender
) -> MessageOut:
    svc.request_password_reset(db, data.email, sender=sender, settings=settings)
    return MessageOut(
        message="Se houver uma conta com este e-mail, enviamos um link para criar uma nova senha."
    )


@router.post("/reset-password", response_model=MessageOut)
def reset_password(data: ResetPasswordIn, db: DbSession) -> MessageOut:
    if not svc.reset_password(db, data.token, data.password):
        raise INVALID_LINK
    return MessageOut(message="Senha alterada. Entre com a nova senha.")


# --- Login com Google e GitHub ---

OAUTH_COOKIE = "jc_oauth"
OAUTH_COOKIE_PATH = "/api/v1/auth/oauth"
OAuthHttp = Annotated[httpx.Client, Depends(oauth.get_oauth_http)]


def _safe_next(next_path: str | None) -> str:
    if next_path and next_path.startswith("/") and not next_path.startswith("//"):
        return next_path
    return "/"


def _login_error(settings: AppSettings, code: str) -> RedirectResponse:
    resp = RedirectResponse(f"{settings.app_url}/login?erro={code}", status_code=302)
    resp.delete_cookie(OAUTH_COOKIE, path=OAUTH_COOKIE_PATH, domain=settings.cookie_domain)
    return resp


@router.get("/oauth/providers", response_model=OAuthProvidersOut)
def oauth_providers(settings: AppSettings) -> OAuthProvidersOut:
    return OAuthProvidersOut(providers=oauth.enabled_providers(settings))


@router.get("/oauth/{provider}/authorize", status_code=302, response_class=RedirectResponse)
def oauth_authorize(
    provider: OAuthProvider, settings: AppSettings, next: str | None = None
) -> RedirectResponse:
    try:
        url, state_cookie = oauth.build_authorization(provider, _safe_next(next), settings)
    except oauth.OAuthError as exc:
        return _login_error(settings, exc.code)
    resp = RedirectResponse(url, status_code=302)
    resp.set_cookie(
        OAUTH_COOKIE,
        state_cookie,
        max_age=settings.oauth_state_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=OAUTH_COOKIE_PATH,
        domain=settings.cookie_domain,
    )
    return resp


@router.get("/oauth/{provider}/callback", status_code=302, response_class=RedirectResponse)
def oauth_callback(
    provider: OAuthProvider,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    http: OAuthHttp,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    if error or not code:
        return _login_error(settings, "cancelado")
    try:
        data = oauth.read_state(request.cookies.get(OAUTH_COOKIE), provider, state, settings)
        identity = oauth.fetch_identity(provider, code, data.get("verifier"), settings, http)
        user = oauth.resolve_user(db, provider, identity)
    except oauth.OAuthError as exc:
        log.info("oauth_failed", provider=provider.value, reason=exc.code)
        return _login_error(settings, exc.code)

    tokens = svc.start_session(db, user, settings)
    resp = RedirectResponse(f"{settings.app_url}{_safe_next(data.get('next'))}", status_code=302)
    set_session_cookies(
        resp, access=tokens.access, refresh=tokens.refresh, csrf=tokens.csrf, settings=settings
    )
    resp.delete_cookie(OAUTH_COOKIE, path=OAUTH_COOKIE_PATH, domain=settings.cookie_domain)
    log.info("login_succeeded_oauth", user_id=str(user.id), provider=provider.value)
    return resp
