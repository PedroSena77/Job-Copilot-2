import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models import User
from app.models.base import enum_check
from app.models.enums import WorkMode
from app.schemas.discovery import SavedSearchIn
from app.schemas.identity import ProfileUpdate, RegisterIn, UserOut
from app.schemas.resumes import ResumeItemCreate


def test_user_out_never_exposes_password_hash() -> None:
    user = User(
        id=uuid.uuid4(),
        email="pessoa@example.com",
        password_hash="argon2$segredo",
        full_name="Pessoa",
        email_verified_at=None,
        ai_monthly_budget_usd=Decimal("5"),
        created_at=datetime.now(UTC),
    )
    dumped = UserOut.model_validate(user).model_dump()
    assert "password_hash" not in dumped
    assert "argon2$segredo" not in str(dumped)


def test_input_schemas_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        ProfileUpdate.model_validate({"seniority": "mid", "user_id": str(uuid.uuid4())})


def test_profile_rejects_values_outside_enums() -> None:
    with pytest.raises(ValidationError):
        ProfileUpdate.model_validate({"seniority": "ninja"})
    with pytest.raises(ValidationError):
        ProfileUpdate.model_validate({"work_modes": ["teletransporte"]})
    ok = ProfileUpdate.model_validate({"work_modes": ["remote", "hybrid"]})
    assert ok.work_modes == [WorkMode.REMOTE, WorkMode.HYBRID]


def test_resume_item_dates_must_be_consistent() -> None:
    with pytest.raises(ValidationError, match="end_date"):
        ResumeItemCreate(type="experience", start_date=date(2024, 1, 1), end_date=date(2023, 1, 1))
    with pytest.raises(ValidationError, match="atual"):
        ResumeItemCreate(type="experience", is_current=True, end_date=date(2024, 1, 1))
    ResumeItemCreate(type="experience", start_date=date(2021, 3, 1), is_current=True)


def test_register_requires_valid_email_and_long_password() -> None:
    with pytest.raises(ValidationError):
        RegisterIn(email="nao-e-email", password="x" * 12)
    with pytest.raises(ValidationError):
        RegisterIn(email="pessoa@example.com", password="curta")


def test_saved_search_needs_keywords_and_defaults_to_all_aggregators() -> None:
    with pytest.raises(ValidationError):
        SavedSearchIn(name="Vazia", keywords=[])
    search = SavedSearchIn(name="Back-end", keywords=["python"])
    assert {s.value for s in search.sources} == {"jooble", "adzuna"}


def test_enum_check_builds_expected_sql() -> None:
    ck = enum_check("work_mode", WorkMode, nullable=True)
    assert str(ck.sqltext) == ("work_mode IS NULL OR work_mode IN ('onsite', 'hybrid', 'remote')")
