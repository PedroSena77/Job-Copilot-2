from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse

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
from app.core.rate_limit import RateLimiter, get_rate_limiter
from app.schemas.auth import EmailIn, LoginIn, MessageOut, ResetPasswordIn, SessionOut, TokenIn
from app.schemas.identity import RegisterIn, UserOut
from app.services import auth as svc

router = APIRouter(prefix="/auth", tags=["auth"])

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
