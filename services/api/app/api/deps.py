"""Dependências compartilhadas dos endpoints: usuário logado e proteção CSRF."""

import secrets
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User
from app.models.enums import ConsentPurpose

ACCESS_COOKIE = "jc_access"
REFRESH_COOKIE = "jc_refresh"
CSRF_COOKIE = "jc_csrf"
CSRF_HEADER = "X-CSRF-Token"
REFRESH_PATH = "/api/v1/auth"

DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]

UNAUTHENTICATED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Faça login para continuar."
)


def get_current_user(request: Request, db: DbSession, settings: AppSettings) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    user_id = decode_access_token(token, settings) if token else None
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise UNAUTHENTICATED
    return user


def require_csrf(request: Request) -> None:
    """Double-submit: o front lê o cookie jc_csrf e o repete no header X-CSRF-Token.
    Outro site consegue fazer o navegador enviar cookies, mas não consegue ler o valor."""
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get(CSRF_HEADER, "")
    if not cookie or not secrets.compare_digest(cookie, header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Sessão inválida. Recarregue a página."
        )


CurrentUser = Annotated[User, Depends(get_current_user)]


def set_session_cookies(
    response: Response, *, access: str, refresh: str, csrf: str, settings: Settings
) -> None:
    common = {"secure": settings.cookie_secure, "samesite": "lax", "domain": settings.cookie_domain}
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        max_age=settings.access_token_minutes * 60,
        httponly=True,
        path="/",
        **common,  # type: ignore[arg-type]
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,
        path=REFRESH_PATH,
        **common,  # type: ignore[arg-type]
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        max_age=settings.refresh_token_days * 86400,
        httponly=False,
        path="/",
        **common,  # type: ignore[arg-type]
    )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    for name, path in (
        (ACCESS_COOKIE, "/"),
        (REFRESH_COOKIE, REFRESH_PATH),
        (CSRF_COOKIE, "/"),
    ):
        response.delete_cookie(name, path=path, domain=settings.cookie_domain)


def require_consent(purpose: ConsentPurpose) -> Callable[..., None]:
    """Bloqueia o recurso até a pessoa autorizar a finalidade (ex.: processamento por IA)."""

    def check(user: CurrentUser, db: DbSession) -> None:
        from app.services.privacy import has_consent

        if not has_consent(db, user.id, purpose):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Autorize este uso dos seus dados em Configurações, seção Privacidade.",
            )

    return check
