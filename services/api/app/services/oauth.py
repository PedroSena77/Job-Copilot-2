"""Login com Google e GitHub (OAuth 2.0 / OpenID Connect).

Só a identidade do provedor é guardada (oauth_accounts); tokens de acesso dos provedores
são usados uma única vez para ler o perfil e descartados (decisão #3 e data-model).
"""

import base64
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import JWT_ALGORITHM
from app.models import OAuthAccount, User
from app.models.enums import OAuthProvider
from app.services.auth import find_user_by_email, normalize_email, revoke_all_sessions

log = get_logger(__name__)

STATE_TOKEN_TYPE = "oauth_state"  # noqa: S105 - tipo do JWT, não é segredo


class OAuthError(Exception):
    """`code` vira ?erro=<code> na tela de login (mensagem amigável no front)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ProviderConfig:
    authorize_url: str
    token_url: str
    scope: str
    pkce: bool


PROVIDERS: dict[OAuthProvider, ProviderConfig] = {
    OAuthProvider.GOOGLE: ProviderConfig(
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",  # noqa: S106 - URL, não é senha
        scope="openid email profile",
        pkce=True,
    ),
    OAuthProvider.GITHUB: ProviderConfig(
        authorize_url="https://github.com/login/oauth/authorize",
        token_url="https://github.com/login/oauth/access_token",  # noqa: S106 - URL
        scope="read:user user:email",
        pkce=False,
    ),
}


@dataclass(frozen=True)
class ProviderIdentity:
    account_id: str
    email: str
    email_verified: bool
    name: str | None


def _credentials(provider: OAuthProvider, settings: Settings) -> tuple[str, str] | None:
    if provider is OAuthProvider.GOOGLE:
        cid, secret = settings.google_client_id, settings.google_client_secret
    else:
        cid, secret = settings.github_client_id, settings.github_client_secret
    if not cid or not secret or not secret.get_secret_value():
        return None
    return cid, secret.get_secret_value()


def enabled_providers(settings: Settings) -> list[OAuthProvider]:
    return [p for p in OAuthProvider if _credentials(p, settings)]


def redirect_uri(provider: OAuthProvider, settings: Settings) -> str:
    return f"{settings.api_public_url}/api/v1/auth/oauth/{provider.value}/callback"


# --- state assinado (cookie) ---


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def build_authorization(
    provider: OAuthProvider, next_path: str, settings: Settings
) -> tuple[str, str]:
    """Retorna (URL do provedor, cookie de state assinado)."""
    creds = _credentials(provider, settings)
    if creds is None:
        raise OAuthError("provedor_indisponivel")
    cfg = PROVIDERS[provider]
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48) if cfg.pkce else None
    params: dict[str, str] = {
        "client_id": creds[0],
        "redirect_uri": redirect_uri(provider, settings),
        "response_type": "code",
        "scope": cfg.scope,
        "state": state,
    }
    if verifier:
        params |= {"code_challenge": _pkce_challenge(verifier), "code_challenge_method": "S256"}
    if provider is OAuthProvider.GOOGLE:
        params["prompt"] = "select_account"
    now = datetime.now(UTC)
    cookie = jwt.encode(
        {
            "type": STATE_TOKEN_TYPE,
            "provider": provider.value,
            "state": state,
            "verifier": verifier,
            "next": next_path,
            "iat": now,
            "exp": now + timedelta(minutes=settings.oauth_state_minutes),
        },
        settings.jwt_secret.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )
    return f"{cfg.authorize_url}?{urlencode(params)}", cookie


def read_state(
    cookie: str | None, provider: OAuthProvider, state: str | None, settings: Settings
) -> dict[str, Any]:
    if not cookie or not state:
        raise OAuthError("sessao_expirada")
    try:
        data: dict[str, Any] = jwt.decode(
            cookie, settings.jwt_secret.get_secret_value(), algorithms=[JWT_ALGORITHM]
        )
    except jwt.PyJWTError:
        raise OAuthError("sessao_expirada") from None
    valid = (
        data.get("type") == STATE_TOKEN_TYPE
        and data.get("provider") == provider.value
        and secrets.compare_digest(str(data.get("state", "")), state)
    )
    if not valid:
        raise OAuthError("sessao_expirada")
    return data


# --- troca de código e leitura do perfil ---


def _json(resp: httpx.Response) -> Any:
    if resp.status_code >= 400:
        raise OAuthError("falha_provedor")
    return resp.json()


def fetch_identity(
    provider: OAuthProvider,
    code: str,
    verifier: str | None,
    settings: Settings,
    http: httpx.Client,
) -> ProviderIdentity:
    creds = _credentials(provider, settings)
    if creds is None:
        raise OAuthError("provedor_indisponivel")
    form = {
        "client_id": creds[0],
        "client_secret": creds[1],
        "code": code,
        "redirect_uri": redirect_uri(provider, settings),
        "grant_type": "authorization_code",
    }
    if verifier:
        form["code_verifier"] = verifier
    try:
        token = _json(
            http.post(
                PROVIDERS[provider].token_url, data=form, headers={"Accept": "application/json"}
            )
        )
        access = token.get("access_token") if isinstance(token, dict) else None
        if not access:
            raise OAuthError("falha_provedor")
        auth = {"Authorization": f"Bearer {access}", "Accept": "application/json"}
        if provider is OAuthProvider.GOOGLE:
            info = _json(http.get("https://openidconnect.googleapis.com/v1/userinfo", headers=auth))
            return ProviderIdentity(
                account_id=str(info["sub"]),
                email=str(info.get("email", "")),
                email_verified=bool(info.get("email_verified")),
                name=info.get("name"),
            )
        user = _json(http.get("https://api.github.com/user", headers=auth))
        emails = _json(http.get("https://api.github.com/user/emails", headers=auth))
        primary = next((e for e in emails if e.get("primary") and e.get("verified")), None)
        return ProviderIdentity(
            account_id=str(user["id"]),
            email=str(primary["email"]) if primary else "",
            email_verified=primary is not None,
            name=user.get("name") or user.get("login"),
        )
    except httpx.HTTPError:
        raise OAuthError("falha_provedor") from None
    except (KeyError, TypeError, ValueError):
        raise OAuthError("falha_provedor") from None


# --- vínculo com a conta local ---


def resolve_user(db: Session, provider: OAuthProvider, identity: ProviderIdentity) -> User:
    """Conta já vinculada → entra nela.

    Senão, com e-mail verificado pelo provedor, vincula à conta de mesmo e-mail ou cria uma nova.
    E-mail não verificado nunca vincula (evita tomada de conta).
    """
    linked = db.scalar(
        select(OAuthAccount).where(
            OAuthAccount.provider == provider.value,
            OAuthAccount.provider_account_id == identity.account_id,
        )
    )
    if linked is not None:
        user = db.get(User, linked.user_id)
        if user is None:  # pragma: no cover - FK garante
            raise OAuthError("falha_provedor")
        return user

    if not identity.email or not identity.email_verified:
        raise OAuthError("email_nao_verificado")

    now = datetime.now(UTC)
    found = find_user_by_email(db, identity.email)
    if found is None:
        user = User(
            email=normalize_email(identity.email),
            password_hash=None,
            full_name=identity.name,
            email_verified_at=now,
        )
        db.add(user)
        db.flush()
        log.info("user_registered_oauth", user_id=str(user.id), provider=provider.value)
    else:
        user = found
        if user.email_verified_at is None:
            # A conta local nunca provou ser dona do e-mail: pode ter sido criada por outra
            # pessoa. A senha dela é anulada e as sessões encerradas antes do vínculo.
            user.password_hash = None
            revoke_all_sessions(db, user.id)
            user.email_verified_at = now
        log.info("oauth_linked", user_id=str(user.id), provider=provider.value)

    db.add(
        OAuthAccount(
            id=uuid.uuid4(),
            user_id=user.id,
            provider=provider.value,
            provider_account_id=identity.account_id,
        )
    )
    db.flush()
    return user


@lru_cache
def _client() -> httpx.Client:
    return httpx.Client(timeout=10)


def get_oauth_http() -> httpx.Client:
    return _client()
