from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import EmailStr, Field

from app.models.enums import ConsentPurpose, Seniority, WorkMode
from app.schemas.common import ORMOut, Schema


class UserOut(ORMOut):
    """Nunca inclui password_hash."""

    email: str
    full_name: str | None
    email_verified_at: datetime | None
    ai_monthly_budget_usd: Decimal
    has_password: bool = False
    linked_providers: list[str] = Field(default_factory=list)


class UserUpdate(Schema):
    full_name: str | None = Field(default=None, max_length=200)


class RegisterIn(Schema):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)


class ConsentChoice(Schema):
    purpose: ConsentPurpose
    granted: bool


class ConsentUpdateIn(Schema):
    """A versão da política é definida pelo servidor (a vigente), nunca pelo cliente."""

    items: list[ConsentChoice] = Field(min_length=1, max_length=len(ConsentPurpose))


class ConsentItemOut(Schema):
    purpose: ConsentPurpose
    granted: bool
    required: bool
    policy_version: str | None
    updated_at: datetime | None


class ConsentStateOut(Schema):
    policy_version: str
    onboarding_complete: bool
    items: list[ConsentItemOut]


class DeleteAccountIn(Schema):
    confirmation: Literal["EXCLUIR"]
    # Contas com senha confirmam com a senha; contas só Google/GitHub, digitando o e-mail.
    password: str | None = Field(default=None, max_length=128)
    confirm_email: str | None = Field(default=None, max_length=320)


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


_URL = r"^https?://[^\s]+$"


class ContactIn(Schema):
    """Dados de contato do CV exportado. Ficam só no app e no arquivo; nunca vão para a IA."""

    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40, pattern=r"^[\d\s()+.-]{8,40}$")
    city: str | None = Field(default=None, max_length=120)
    linkedin_url: str | None = Field(default=None, max_length=300, pattern=_URL)
    website_url: str | None = Field(default=None, max_length=300, pattern=_URL)


class ContactOut(ORMOut):
    full_name: str
    email: str | None
    phone: str | None
    city: str | None
    linkedin_url: str | None
    website_url: str | None
