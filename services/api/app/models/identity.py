import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import JSONB, Base, Created, TimestampedPk, embedding_column, enum_check, fk
from app.models.enums import ConsentPurpose, OAuthProvider, Seniority


class User(TimestampedPk, Base):
    __tablename__ = "users"
    __table_args__ = (Index("uq_users_email_lower", text("lower(email)"), unique=True),)

    email: Mapped[str] = mapped_column(String(320))
    # argon2; NULL quando a conta é só OAuth
    password_hash: Mapped[str | None] = mapped_column(Text)
    full_name: Mapped[str | None] = mapped_column(String(200))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ai_monthly_budget_usd: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), server_default="5", default=Decimal("5")
    )


class OAuthAccount(Created, Base):
    """Só identidade do provedor; tokens de acesso NÃO são armazenados."""

    __tablename__ = "oauth_accounts"
    __table_args__ = (
        UniqueConstraint("provider", "provider_account_id"),
        enum_check("provider", OAuthProvider),
    )

    user_id: Mapped[uuid.UUID] = fk("users.id")
    provider: Mapped[str] = mapped_column(String(20))
    provider_account_id: Mapped[str] = mapped_column(String(255))


class Consent(Created, Base):
    """Registro imutável: mudar um consentimento cria nova linha."""

    __tablename__ = "consents"
    __table_args__ = (enum_check("purpose", ConsentPurpose),)

    user_id: Mapped[uuid.UUID] = fk("users.id")
    purpose: Mapped[str] = mapped_column(String(40))
    policy_version: Mapped[str] = mapped_column(String(40))
    granted: Mapped[bool] = mapped_column(Boolean)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Profile(TimestampedPk, Base):
    __tablename__ = "profiles"
    __table_args__ = (enum_check("seniority", Seniority, nullable=True),)

    user_id: Mapped[uuid.UUID] = fk("users.id", unique=True)
    target_roles: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    seniority: Mapped[str | None] = mapped_column(String(20))
    locations: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    work_modes: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    salary_expectation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    languages: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    industries: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    constraints: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    embedding: Mapped[Any] = embedding_column()


class CVContact(TimestampedPk, Base):
    """Dados de contato que vão no topo do CV exportado. Nunca são enviados à IA."""

    __tablename__ = "cv_contacts"

    user_id: Mapped[uuid.UUID] = fk("users.id", unique=True)
    full_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(40))
    city: Mapped[str | None] = mapped_column(String(120))
    linkedin_url: Mapped[str | None] = mapped_column(String(300))
    website_url: Mapped[str | None] = mapped_column(String(300))


class AccountDeletion(Created, Base):
    """Prova anônima de exclusão de conta (LGPD): sem nenhum dado pessoal."""

    __tablename__ = "account_deletions"

    user_hash: Mapped[str] = mapped_column(String(128))
    deleted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
