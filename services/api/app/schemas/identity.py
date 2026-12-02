from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import EmailStr, Field

from app.models.enums import ConsentPurpose, Seniority, WorkMode
from app.schemas.common import ORMOut, Schema


class UserOut(ORMOut):
    """Nunca inclui password_hash."""

    email: str
    full_name: str | None
    email_verified_at: datetime | None
    ai_monthly_budget_usd: Decimal


class UserUpdate(Schema):
    full_name: str | None = Field(default=None, max_length=200)


class RegisterIn(Schema):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)


class ConsentIn(Schema):
    purpose: ConsentPurpose
    granted: bool
    policy_version: str = Field(min_length=1, max_length=40)


class ConsentOut(ORMOut):
    purpose: ConsentPurpose
    granted: bool
    policy_version: str
    granted_at: datetime
    revoked_at: datetime | None


class LanguageSkill(Schema):
    language: str = Field(min_length=1, max_length=60)
    level: str | None = Field(default=None, max_length=40)


class ProfileUpdate(Schema):
    target_roles: list[str] = Field(default_factory=list, max_length=20)
    seniority: Seniority | None = None
    locations: list[str] = Field(default_factory=list, max_length=20)
    work_modes: list[WorkMode] = Field(default_factory=list)
    salary_expectation: dict[str, Any] | None = None
    languages: list[LanguageSkill] = Field(default_factory=list, max_length=20)
    industries: list[str] = Field(default_factory=list, max_length=20)
    constraints: dict[str, Any] = Field(default_factory=dict)


class ProfileOut(ORMOut):
    target_roles: list[str]
    seniority: Seniority | None
    locations: list[str]
    work_modes: list[WorkMode]
    salary_expectation: dict[str, Any] | None
    languages: list[LanguageSkill]
    industries: list[str]
    constraints: dict[str, Any]
    updated_at: datetime
