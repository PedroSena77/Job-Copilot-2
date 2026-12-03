"""Login com Google e GitHub com provedores simulados (sem rede)."""

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import Settings, get_settings
from app.core.email import OutgoingEmail, get_email_sender
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter
from app.main import app
from app.models import OAuthAccount, User
from app.services.oauth import get_oauth_http

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]

API_DIR = Path(__file__).resolve().parents[1]
APP_URL = "http://app.test"
PROVIDER_TOKEN = "token-do-provedor-nao-pode-ser-salvo"


class FakeProviders:
    """Responde como Google e GitHub. `google`/`github_*` definem o perfil devolvido."""

    def __init__(self) -> None:
        self.google: dict[str, Any] = {
            "sub": "g-123",
            "email": "pessoa@gmail.com",
            "email_verified": True,
            "name": "Pessoa Google",
        }
        self.github_user: dict[str, Any] = {"id": 987, "login": "pessoa", "name": None}
        self.github_emails: list[dict[str, Any]] = [
            {"email": "pessoa@users.github.com", "primary": False, "verified": True},
            {"email": "pessoa@example.com", "primary": True, "verified": True},
        ]
        self.fail = False
        self.token_requests: list[dict[str, list[str]]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.fail:
            return httpx.Response(500)
        url = str(request.url)
        if url.startswith(("https://oauth2.googleapis.com/token", "https://github.com/login")):
            self.token_requests.append(parse_qs(request.content.decode()))
            return httpx.Response(200, json={"access_token": PROVIDER_TOKEN})
        assert request.headers["Authorization"] == f"Bearer {PROVIDER_TOKEN}"
        if url.endswith("/v1/userinfo"):
            return httpx.Response(200, json=self.google)
        if url.endswith("/user/emails"):
            return httpx.Response(200, json=self.github_emails)
        if url.endswith("/user"):
            return httpx.Response(200, json=self.github_user)
        return httpx.Response(404)


@pytest.fixture(scope="module", autouse=True)
def schema() -> None:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    command.upgrade(cfg, "head")


def _truncate() -> None:
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users CASCADE"))
    engine.dispose()


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "app_url": APP_URL,
        "api_public_url": "http://api.test",
        "google_client_id": "google-id",
        "google_client_secret": SecretStr("google-secret"),
        "github_client_id": "github-id",
        "github_client_secret": SecretStr("github-secret"),
    }
    return Settings(**(base | overrides))


@pytest.fixture
def providers() -> FakeProviders:
    return FakeProviders()


@pytest.fixture
def make_client(providers: FakeProviders) -> Iterator[Callable[..., TestClient]]:
    _truncate()
    http = httpx.Client(transport=httpx.MockTransport(providers.handler))
    sent: list[OutgoingEmail] = []

    def build(**overrides: Any) -> TestClient:
        settings = _settings(**overrides)
        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[get_oauth_http] = lambda: http
        app.dependency_overrides[get_rate_limiter] = MemoryRateLimiter
        app.dependency_overrides[get_email_sender] = lambda: type(
            "S", (), {"send": lambda self, m: sent.append(m)}
        )()
        return TestClient(app, follow_redirects=False)

    yield build
    app.dependency_overrides.clear()
    _truncate()


def _db() -> Session:
    return Session(create_engine(os.environ["DATABASE_URL"]))


def _login_with(client: TestClient, provider: str, next_path: str = "/") -> httpx.Response:
    start = client.get(f"/api/v1/auth/oauth/{provider}/authorize", params={"next": next_path})
    assert start.status_code == 302
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    resp: httpx.Response = client.get(
        f"/api/v1/auth/oauth/{provider}/callback", params={"code": "codigo", "state": state}
    )
    return resp


def test_only_configured_providers_are_offered(make_client: Callable[..., TestClient]) -> None:
    assert make_client().get("/api/v1/auth/oauth/providers").json() == {
        "providers": ["google", "github"]
    }
    none = make_client(google_client_id=None, github_client_secret=None)
    assert none.get("/api/v1/auth/oauth/providers").json() == {"providers": []}
    resp = none.get("/api/v1/auth/oauth/google/authorize")
    assert resp.headers["location"] == f"{APP_URL}/login?erro=provedor_indisponivel"


def test_authorize_redirects_with_state_and_pkce(make_client: Callable[..., TestClient]) -> None:
    resp = make_client().get("/api/v1/auth/oauth/google/authorize")
    location = urlparse(resp.headers["location"])
    params = parse_qs(location.query)
    assert location.netloc == "accounts.google.com"
    assert params["redirect_uri"] == ["http://api.test/api/v1/auth/oauth/google/callback"]
    assert params["code_challenge_method"] == ["S256"]
    assert len(params["state"][0]) > 20
    cookie = next(c for c in resp.headers.get_list("set-cookie") if c.startswith("jc_oauth="))
    assert "HttpOnly" in cookie and "Path=/api/v1/auth/oauth" in cookie


def test_google_login_creates_verified_account_and_session(
    make_client: Callable[..., TestClient], providers: FakeProviders
) -> None:
    client = make_client()
    resp = _login_with(client, "google", next_path="/candidaturas")
    assert resp.status_code == 302
    assert resp.headers["location"] == f"{APP_URL}/candidaturas"
    me = client.get("/api/v1/me").json()
    assert me["email"] == "pessoa@gmail.com"
    assert me["full_name"] == "Pessoa Google"
    assert me["email_verified_at"] is not None
    # PKCE: o verificador foi enviado na troca do código.
    assert providers.token_requests[0]["code_verifier"]

    with _db() as db:
        user = db.scalars(select(User)).one()
        assert user.password_hash is None
        account = db.scalars(select(OAuthAccount)).one()
        assert (account.provider, account.provider_account_id) == ("google", "g-123")
        dump = str([getattr(account, col.key) for col in OAuthAccount.__table__.c])
        assert PROVIDER_TOKEN not in dump


def test_second_login_reuses_the_same_account(make_client: Callable[..., TestClient]) -> None:
    _login_with(make_client(), "google")
    _login_with(make_client(), "google")
    with _db() as db:
        assert len(db.scalars(select(User)).all()) == 1
        assert len(db.scalars(select(OAuthAccount)).all()) == 1


def test_github_uses_primary_verified_email(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    assert _login_with(client, "github").headers["location"] == f"{APP_URL}/"
    me = client.get("/api/v1/me").json()
    assert me["email"] == "pessoa@example.com"
    assert me["full_name"] == "pessoa"


def test_unverified_email_is_refused(
    make_client: Callable[..., TestClient], providers: FakeProviders
) -> None:
    providers.github_emails = [{"email": "x@example.com", "primary": True, "verified": False}]
    resp = _login_with(make_client(), "github")
    assert resp.headers["location"] == f"{APP_URL}/login?erro=email_nao_verificado"
    with _db() as db:
        assert db.scalars(select(User)).all() == []


def test_links_to_existing_verified_account_keeping_password(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client()
    client.post(
        "/api/v1/auth/register", json={"email": "pessoa@gmail.com", "password": "senha-forte-123"}
    )
    with _db() as db:
        user = db.scalars(select(User)).one()
        user.email_verified_at = user.created_at
        db.commit()
    _login_with(client, "google")
    login = client.post(
        "/api/v1/auth/login", json={"email": "pessoa@gmail.com", "password": "senha-forte-123"}
    )
    assert login.status_code == 200


def test_unverified_preexisting_account_loses_password_when_linked(
    make_client: Callable[..., TestClient],
) -> None:
    """Alguém cadastra o e-mail de outra pessoa antes dela. Quando a dona do e-mail entra
    com o Google, a senha do intruso é anulada e as sessões dele caem."""
    intruder = make_client()
    intruder.post(
        "/api/v1/auth/register", json={"email": "pessoa@gmail.com", "password": "senha-do-intruso"}
    )
    assert (
        intruder.post(
            "/api/v1/auth/login",
            json={"email": "pessoa@gmail.com", "password": "senha-do-intruso"},
        ).status_code
        == 200
    )

    _login_with(make_client(), "google")

    assert intruder.post("/api/v1/auth/refresh").status_code == 401
    again = intruder.post(
        "/api/v1/auth/login", json={"email": "pessoa@gmail.com", "password": "senha-do-intruso"}
    )
    assert again.status_code == 401


def test_tampered_state_is_rejected(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    client.get("/api/v1/auth/oauth/google/authorize")
    resp = client.get(
        "/api/v1/auth/oauth/google/callback", params={"code": "c", "state": "forjado"}
    )
    assert resp.headers["location"] == f"{APP_URL}/login?erro=sessao_expirada"


def test_cancel_and_provider_failure_return_to_login(
    make_client: Callable[..., TestClient], providers: FakeProviders
) -> None:
    client = make_client()
    denied = client.get(
        "/api/v1/auth/oauth/google/callback", params={"error": "access_denied", "state": "x"}
    )
    assert denied.headers["location"] == f"{APP_URL}/login?erro=cancelado"
    providers.fail = True
    assert _login_with(client, "google").headers["location"] == (
        f"{APP_URL}/login?erro=falha_provedor"
    )


def test_external_next_is_ignored(make_client: Callable[..., TestClient]) -> None:
    resp = _login_with(make_client(), "google", next_path="//site-malicioso.com")
    assert resp.headers["location"] == f"{APP_URL}/"
