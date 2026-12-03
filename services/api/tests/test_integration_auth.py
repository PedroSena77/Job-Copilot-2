"""Fluxos de autenticação contra Postgres real (critérios de aceite: Conta e Privacidade)."""

import os
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.core.email import OutgoingEmail, get_email_sender
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter
from app.main import app
from app.models import User

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]

API_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "senha-forte-123"
EMAIL = "Pessoa@Example.com"


class FakeSender:
    def __init__(self) -> None:
        self.outbox: list[OutgoingEmail] = []

    def send(self, message: OutgoingEmail) -> None:
        self.outbox.append(message)

    def token_from_last(self) -> str:
        match = re.search(r"token=([\w-]+)", self.outbox[-1].text)
        assert match, self.outbox[-1].text
        return match.group(1)


@pytest.fixture(scope="module", autouse=True)
def schema() -> None:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    command.upgrade(cfg, "head")


@pytest.fixture
def sender() -> FakeSender:
    return FakeSender()


def _truncate_users() -> None:
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users CASCADE"))
    engine.dispose()


@pytest.fixture
def client(sender: FakeSender) -> Iterator[TestClient]:
    _truncate_users()  # começa limpo mesmo se o banco tiver dados de outro uso
    limiter = MemoryRateLimiter()
    app.dependency_overrides[get_email_sender] = lambda: sender
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    _truncate_users()


def _user() -> User:
    engine = create_engine(os.environ["DATABASE_URL"])
    with Session(engine) as s:
        user = s.scalars(select(User)).one()
    engine.dispose()
    return user


def _register(client: TestClient, email: str = EMAIL) -> None:
    resp = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 202


def _login(client: TestClient, password: str = PASSWORD) -> int:
    resp = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": password})
    return int(resp.status_code)


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("jc_csrf") or ""}


def test_register_stores_hashed_password_and_sends_confirmation(
    client: TestClient, sender: FakeSender
) -> None:
    _register(client)
    user = _user()
    assert user.email == "pessoa@example.com"
    assert user.password_hash and PASSWORD not in user.password_hash
    assert user.password_hash.startswith("$argon2")
    assert "/verificar-email?token=" in sender.outbox[-1].text


def test_register_does_not_reveal_existing_accounts(client: TestClient, sender: FakeSender) -> None:
    _register(client)
    first = client.post("/api/v1/auth/register", json={"email": EMAIL, "password": PASSWORD})
    again = client.post(
        "/api/v1/auth/register", json={"email": "PESSOA@example.com", "password": PASSWORD}
    )
    assert again.status_code == first.status_code == 202
    assert again.json() == first.json()
    assert "já existe" in sender.outbox[-1].text
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
    engine.dispose()


def test_weak_password_is_rejected(client: TestClient) -> None:
    resp = client.post("/api/v1/auth/register", json={"email": EMAIL, "password": "curta"})
    assert resp.status_code == 422


def test_login_errors_are_identical_for_wrong_password_and_unknown_email(
    client: TestClient,
) -> None:
    _register(client)
    wrong = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": "errada-123456"})
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "ninguem@example.com", "password": PASSWORD}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_login_sets_protected_cookies_and_me_works(client: TestClient) -> None:
    _register(client)
    resp = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert resp.status_code == 200
    assert "password_hash" not in resp.text
    cookies = resp.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("jc_access="))
    refresh = next(c for c in cookies if c.startswith("jc_refresh="))
    csrf = next(c for c in cookies if c.startswith("jc_csrf="))
    assert "HttpOnly" in access and "SameSite=lax" in access
    assert "HttpOnly" in refresh and "Path=/api/v1/auth" in refresh
    assert "HttpOnly" not in csrf  # o front precisa ler para repetir no header

    me = client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["email"] == "pessoa@example.com"
    assert me.json()["email_verified_at"] is None


def test_me_requires_login(client: TestClient) -> None:
    assert client.get("/api/v1/me").status_code == 401


def test_login_is_blocked_after_too_many_failures(client: TestClient) -> None:
    _register(client)
    for _ in range(5):
        assert _login(client, "errada-123456") == 401
    assert _login(client) == 429  # bloqueado mesmo com a senha certa


def test_email_confirmation_link_works_once(client: TestClient, sender: FakeSender) -> None:
    _register(client)
    token = sender.token_from_last()
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert _user().email_verified_at is not None
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 400


def test_refresh_rotates_and_detects_reuse(client: TestClient) -> None:
    _register(client)
    _login(client)
    old_refresh = client.cookies.get("jc_refresh", path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 200
    new_refresh = client.cookies.get("jc_refresh", path="/api/v1/auth")
    assert new_refresh and new_refresh != old_refresh

    # Alguém reusa o token antigo: todas as sessões caem, inclusive a nova.
    client.cookies.set("jc_refresh", old_refresh or "", path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    client.cookies.set("jc_refresh", new_refresh, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_requires_csrf_and_ends_session(client: TestClient) -> None:
    _register(client)
    _login(client)
    assert client.post("/api/v1/auth/logout").status_code == 403
    assert client.post("/api/v1/auth/logout", headers=_csrf(client)).status_code == 200
    assert client.get("/api/v1/me").status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_password_reset_flow(client: TestClient, sender: FakeSender) -> None:
    _register(client)
    _login(client)
    old_refresh = client.cookies.get("jc_refresh", path="/api/v1/auth")
    sent_before = len(sender.outbox)

    unknown = client.post("/api/v1/auth/forgot-password", json={"email": "x@example.com"})
    known = client.post("/api/v1/auth/forgot-password", json={"email": EMAIL})
    assert unknown.status_code == known.status_code == 202
    assert unknown.json() == known.json()
    assert len(sender.outbox) == sent_before + 1  # só a conta existente recebe e-mail

    token = sender.token_from_last()
    new_password = "nova-senha-456"
    resp = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": new_password}
    )
    assert resp.status_code == 200
    assert _login(client) == 401
    assert _login(client, new_password) == 200
    # Sessões anteriores à troca de senha foram encerradas.
    client.cookies.set("jc_refresh", old_refresh or "", path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    reuse = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "outra-senha-789"}
    )
    assert reuse.status_code == 400


def test_logs_never_contain_email_or_password(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    _register(client)
    _login(client)
    _login(client, "errada-123456")
    out = capsys.readouterr().out.lower()
    assert "pessoa@example.com" not in out
    assert PASSWORD not in out
