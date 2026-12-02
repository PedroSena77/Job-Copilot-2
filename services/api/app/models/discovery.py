"""Descoberta de vagas: buscas salvas, catálogo global de ATS, alertas por e-mail."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import JSONB, Base, Created, TimestampedPk, embedding_column, enum_check, fk
from app.models.enums import (
    ATS,
    AlertInboxStatus,
    BoardDiscoveredVia,
    BoardStatus,
    ConnectorRunStatus,
    DiscoveredJobStatus,
    DiscoverySource,
    EmailAuthResult,
    InboundMessageStatus,
    SearchFrequency,
)


class SavedSearch(TimestampedPk, Base):
    __tablename__ = "saved_searches"
    __table_args__ = (enum_check("frequency", SearchFrequency),)

    user_id: Mapped[uuid.UUID] = fk("users.id")
    name: Mapped[str] = mapped_column(String(120))
    keywords: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    locations: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    work_modes: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    seniority: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    sources: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    frequency: Mapped[str] = mapped_column(String(10), default=SearchFrequency.DAILY.value)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CompanyBoard(TimestampedPk, Base):
    """GLOBAL (sem user_id): quadro público de vagas mantido pelo app."""

    __tablename__ = "company_boards"
    __table_args__ = (
        UniqueConstraint("ats", "board_token"),
        enum_check("ats", ATS),
        enum_check("discovered_via", BoardDiscoveredVia),
        enum_check("status", BoardStatus),
        enum_check("check_frequency", SearchFrequency),
    )

    ats: Mapped[str] = mapped_column(String(20))
    board_token: Mapped[str] = mapped_column(String(200))
    company_name: Mapped[str | None] = mapped_column(String(200))
    discovered_via: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default=BoardStatus.ACTIVE.value)
    check_frequency: Mapped[str] = mapped_column(String(10), default=SearchFrequency.DAILY.value)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_job_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class BoardJob(Base):
    """GLOBAL: vaga pública de um quadro de ATS."""

    __tablename__ = "board_jobs"
    __table_args__ = (UniqueConstraint("company_board_id", "external_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_board_id: Mapped[uuid.UUID] = fk("company_boards.id")
    external_id: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(300))
    work_mode: Mapped[str | None] = mapped_column(String(20))
    department: Mapped[str | None] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    embedding: Mapped[Any] = embedding_column()
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CompanyFollow(Created, Base):
    __tablename__ = "company_follows"
    __table_args__ = (UniqueConstraint("user_id", "company_board_id"),)

    user_id: Mapped[uuid.UUID] = fk("users.id")
    company_board_id: Mapped[uuid.UUID] = fk("company_boards.id")


class AlertInbox(Created, Base):
    __tablename__ = "alert_inboxes"
    __table_args__ = (enum_check("status", AlertInboxStatus),)

    user_id: Mapped[uuid.UUID] = fk("users.id")
    address_token: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(
        String(30), default=AlertInboxStatus.PENDING_VERIFICATION.value
    )
    verification_payload_encrypted: Mapped[str | None] = mapped_column(Text)
    verification_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InboundAlertMessage(Created, Base):
    """Só metadados: o corpo do e-mail nunca é armazenado."""

    __tablename__ = "inbound_alert_messages"
    __table_args__ = (
        enum_check("auth_result", EmailAuthResult),
        enum_check("status", InboundMessageStatus),
    )

    alert_inbox_id: Mapped[uuid.UUID] = fk("alert_inboxes.id")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sender_domain: Mapped[str] = mapped_column(String(255))
    auth_result: Mapped[str] = mapped_column(String(10))
    parser: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(30))
    jobs_extracted: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class DiscoveredJob(Base):
    """Vaga descoberta para UM usuário (de qualquer camada), antes de virar `jobs`."""

    __tablename__ = "discovered_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_hash"),
        enum_check("source", DiscoverySource),
        enum_check("status", DiscoveredJobStatus),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = fk("users.id")
    saved_search_id: Mapped[uuid.UUID | None] = fk("saved_searches.id", ondelete="SET NULL")
    company_follow_id: Mapped[uuid.UUID | None] = fk("company_follows.id", ondelete="SET NULL")
    board_job_id: Mapped[uuid.UUID | None] = fk("board_jobs.id", ondelete="SET NULL")
    inbound_alert_message_id: Mapped[uuid.UUID | None] = fk(
        "inbound_alert_messages.id", ondelete="SET NULL"
    )
    job_id: Mapped[uuid.UUID | None] = fk("jobs.id", ondelete="SET NULL")
    source: Mapped[str] = mapped_column(String(20))
    origin_site: Mapped[str | None] = mapped_column(String(40))
    external_id: Mapped[str | None] = mapped_column(String(200))
    canonical_url: Mapped[str] = mapped_column(Text)
    dedupe_hash: Mapped[str] = mapped_column(String(64))
    also_seen_in: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    title: Mapped[str] = mapped_column(String(300))
    company: Mapped[str | None] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(300))
    work_mode: Mapped[str | None] = mapped_column(String(20))
    snippet: Mapped[str | None] = mapped_column(Text)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    embedding: Mapped[Any] = embedding_column()
    prefilter_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    prefilter_reasons: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    low_confidence: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    status: Mapped[str] = mapped_column(String(20), default=DiscoveredJobStatus.NEW.value)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ConnectorRun(Created, Base):
    __tablename__ = "connector_runs"
    __table_args__ = (
        enum_check("source", DiscoverySource),
        enum_check("status", ConnectorRunStatus),
    )

    # NULL em coletas globais (catálogo, consultas agregadas)
    user_id: Mapped[uuid.UUID | None] = fk("users.id")
    saved_search_id: Mapped[uuid.UUID | None] = fk("saved_searches.id", ondelete="SET NULL")
    company_board_id: Mapped[uuid.UUID | None] = fk("company_boards.id", ondelete="SET NULL")
    source: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    items_found: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    items_new: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(100))
    trace_id: Mapped[str | None] = mapped_column(String(64))
