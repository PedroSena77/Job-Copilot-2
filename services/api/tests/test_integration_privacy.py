"""Consentimentos, perfil, exportação e exclusão de conta (critérios de aceite: Privacidade)."""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic.config import Config
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.api.deps import require_consent
from app.core.config import Settings, get_settings
from app.core.email import OutgoingEmail, get_email_sender
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter
from app.core.storage import get_storage_cleaner
from app.db.session import get_db
from app.main import app
from app.models import AccountDeletion, Consent, OAuthAccount, Profile, Resume, ResumeItem, User
from app.models.enums import ConsentPurpose

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]

API_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "senha-forte-123"


@pytest.fixture(scope="module", autouse=True)
def schema() -> None:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    command.upgrade(cfg, "head")


def _truncate() -> None:
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users, account_deletions CASCADE"))
    engine.dispose()


def _db() -> Session:
    return Session(create_engine(os.environ["DATABASE_URL"]))


class Cleaned:
    def __init__(self) -> None:
        self.prefixes: list[str] = []

    def __call__(self, prefix: str) -> int:
        self.prefixes.append(prefix)
        return 0


@pytest.fixture
def cleaned() -> Cleaned:
    return Cleaned()


@pytest.fixture
def client(cleaned: Cleaned) -> Iterator[TestClient]:
    _truncate()
    sent: list[OutgoingEmail] = []
    app.dependency_overrides[get_email_sender] = lambda: type(
        "S", (), {"send": lambda self, m: sent.append(m)}
    )()
    app.dependency_overrides[get_rate_limiter] = MemoryRateLimiter
    app.dependency_overrides[get_storage_cleaner] = lambda: cleaned
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    _truncate()


def _signup(client: TestClient, email: str = "pessoa@example.com") -> None:
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    assert (
        client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code
        == 200
    )


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("jc_csrf") or ""}


def _put_consents(client: TestClient, **choices: bool) -> Any:
    items = [{"purpose": k, "granted": v} for k, v in choices.items()]
    return client.put("/api/v1/consents", json={"items": items}, headers=_csrf(client))


def _consent_rows() -> int:
    with _db() as db:
        return int(db.scalar(select(func.count()).select_from(Consent)) or 0)


# --- Consentimentos ---


def test_new_account_must_accept_terms(client: TestClient) -> None:
    _signup(client)
    state = client.get("/api/v1/consents").json()
    assert state["onboarding_complete"] is False
    assert {i["purpose"]: i["granted"] for i in state["items"]} == {
        p.value: False for p in ConsentPurpose
    }
    assert next(i for i in state["items"] if i["purpose"] == "terms")["required"] is True

    resp = _put_consents(client, terms=True, ai_processing=True, model_training=False)
    assert resp.status_code == 200
    assert resp.json()["onboarding_complete"] is True


def test_consents_are_append_only_and_skip_unchanged(client: TestClient) -> None:
    _signup(client)
    _put_consents(client, terms=True, ai_processing=True)
    assert _consent_rows() == 2
    _put_consents(client, terms=True, ai_processing=True)  # nada mudou
    assert _consent_rows() == 2
    _put_consents(client, ai_processing=False)  # revogação vira linha nova
    assert _consent_rows() == 3
    ai = next(
        i for i in client.get("/api/v1/consents").json()["items"] if i["purpose"] == "ai_processing"
    )
    assert ai["granted"] is False


def test_terms_cannot_be_withdrawn_without_deleting_account(client: TestClient) -> None:
    _signup(client)
    _put_consents(client, terms=True)
    resp = _put_consents(client, terms=False)
    assert resp.status_code == 400
    assert "exclua sua conta" in resp.json()["detail"]


def test_new_policy_version_requires_accepting_again(client: TestClient) -> None:
    _signup(client)
    _put_consents(client, terms=True)
    newer = Settings(privacy_policy_version="2027-01-v2")
    app.dependency_overrides[get_settings] = lambda: newer
    assert client.get("/api/v1/consents").json()["onboarding_complete"] is False
    assert _put_consents(client, terms=True).json()["onboarding_complete"] is True
    with _db() as db:
        versions = db.scalars(select(Consent.policy_version).order_by(Consent.created_at)).all()
    assert versions == ["2026-12-v1", "2027-01-v2"]


def test_consent_changes_require_csrf(client: TestClient) -> None:
    _signup(client)
    resp = client.put("/api/v1/consents", json={"items": [{"purpose": "terms", "granted": True}]})
    assert resp.status_code == 403


def test_features_can_require_a_consent(client: TestClient) -> None:
    """Base para a fase 4: nada de IA sem a autorização `ai_processing`."""
    _signup(client)
    gated = FastAPI()

    @gated.get("/ia", dependencies=[Depends(require_consent(ConsentPurpose.AI_PROCESSING))])
    def ia() -> dict[str, bool]:
        return {"ok": True}

    gated.dependency_overrides[get_db] = app.dependency_overrides.get(get_db, get_db)
    with TestClient(gated) as g:
        g.cookies = client.cookies
        assert g.get("/ia").status_code == 403
        _put_consents(client, terms=True, ai_processing=True)
        assert g.get("/ia").status_code == 200


# --- Perfil e conta ---


def test_profile_starts_empty_and_saves(client: TestClient) -> None:
    _signup(client)
    empty = client.get("/api/v1/profile").json()
    assert empty["target_roles"] == [] and empty["seniority"] is None
    data = {
        "target_roles": ["Desenvolvedora Back-end"],
        "seniority": "mid",
        "locations": ["São Paulo, SP"],
        "work_modes": ["remote", "hybrid"],
        "languages": [{"language": "Inglês", "level": "intermediário"}],
        "industries": ["Fintech"],
    }
    saved = client.put("/api/v1/profile", json=data, headers=_csrf(client))
    assert saved.status_code == 200
    assert client.get("/api/v1/profile").json()["work_modes"] == ["remote", "hybrid"]
    bad = client.put("/api/v1/profile", json={"seniority": "ninja"}, headers=_csrf(client))
    assert bad.status_code == 422
    with _db() as db:
        assert db.scalar(select(func.count()).select_from(Profile)) == 1


def test_update_name_and_account_details(client: TestClient) -> None:
    _signup(client)
    me = client.get("/api/v1/me").json()
    assert me["has_password"] is True and me["linked_providers"] == []
    resp = client.patch("/api/v1/me", json={"full_name": "Pedro"}, headers=_csrf(client))
    assert resp.json()["full_name"] == "Pedro"


# --- Exportação ---


def test_export_contains_my_data_and_no_secrets(client: TestClient) -> None:
    _signup(client, "outra@example.com")  # dados de outra pessoa não podem vazar
    _put_consents(client, terms=True)
    client.cookies.clear()
    _signup(client)
    _put_consents(client, terms=True, ai_processing=True)
    client.put("/api/v1/profile", json={"target_roles": ["Dev"]}, headers=_csrf(client))
    with _db() as db:
        user = db.scalars(select(User).where(User.email == "pessoa@example.com")).one()
        resume = Resume(user_id=user.id, title="CV base")
        db.add(resume)
        db.flush()
        db.add(ResumeItem(resume_id=resume.id, type="experience", company="Lumen"))
        db.commit()

    resp = client.get("/api/v1/me/export")
    assert resp.status_code == 200
    assert "attachment" in resp.headers["content-disposition"]
    data = json.loads(resp.content)
    assert data["account"]["email"] == "pessoa@example.com"
    assert len(data["consents"]) == 2
    assert data["profiles"][0]["target_roles"] == ["Dev"]
    assert data["resume_items"][0]["company"] == "Lumen"
    raw = resp.text
    for secret in ("password_hash", "refresh_token_hash", "token_hash", "$argon2"):
        assert secret not in raw
    assert "outra@example.com" not in raw
    assert "auth_sessions" not in data and "email_tokens" not in data


# --- Exclusão definitiva ---


def test_delete_requires_confirmation_and_password(client: TestClient) -> None:
    _signup(client)
    no_word = client.request(
        "DELETE",
        "/api/v1/me",
        json={"confirmation": "sim", "password": PASSWORD},
        headers=_csrf(client),
    )
    assert no_word.status_code == 422
    wrong = client.request(
        "DELETE",
        "/api/v1/me",
        json={"confirmation": "EXCLUIR", "password": "errada-123456"},
        headers=_csrf(client),
    )
    assert wrong.status_code == 403
    no_csrf = client.request(
        "DELETE", "/api/v1/me", json={"confirmation": "EXCLUIR", "password": PASSWORD}
    )
    assert no_csrf.status_code == 403
    with _db() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 1


def test_delete_removes_everything_and_leaves_anonymous_proof(
    client: TestClient, cleaned: Cleaned
) -> None:
    _signup(client)
    _put_consents(client, terms=True)
    client.put("/api/v1/profile", json={"target_roles": ["Dev"]}, headers=_csrf(client))
    user_id = client.get("/api/v1/me").json()["id"]

    resp = client.request(
        "DELETE",
        "/api/v1/me",
        json={"confirmation": "EXCLUIR", "password": PASSWORD},
        headers=_csrf(client),
    )
    assert resp.status_code == 200
    assert any(c.startswith("jc_access=") for c in resp.headers.get_list("set-cookie"))
    assert client.get("/api/v1/me").status_code == 401
    assert cleaned.prefixes == [f"users/{user_id}/"]
    with _db() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0
        assert db.scalar(select(func.count()).select_from(Consent)) == 0
        proof = db.scalars(select(AccountDeletion)).one()
        assert user_id not in proof.user_hash and "pessoa" not in proof.user_hash


def test_social_only_account_confirms_with_email(client: TestClient) -> None:
    _signup(client)
    with _db() as db:  # simula conta só com Google: sem senha e com vínculo
        user = db.scalars(select(User)).one()
        user.password_hash = None
        db.add(OAuthAccount(user_id=user.id, provider="google", provider_account_id="g-1"))
        db.commit()
    me = client.get("/api/v1/me").json()
    assert me["has_password"] is False and me["linked_providers"] == ["google"]
    wrong = client.request(
        "DELETE",
        "/api/v1/me",
        json={"confirmation": "EXCLUIR", "confirm_email": "x@x.com"},
        headers=_csrf(client),
    )
    assert wrong.status_code == 403
    ok = client.request(
        "DELETE",
        "/api/v1/me",
        json={"confirmation": "EXCLUIR", "confirm_email": "Pessoa@Example.com"},
        headers=_csrf(client),
    )
    assert ok.status_code == 200
