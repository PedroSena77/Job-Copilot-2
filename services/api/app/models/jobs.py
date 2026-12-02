import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import JSONB, Base, TimestampedPk, enum_check, fk
from app.models.enums import (
    DescriptionCompleteness,
    ExtractionStatus,
    JobSource,
    RequirementCategory,
    RequirementPriority,
    Seniority,
    WorkMode,
)


class Job(TimestampedPk, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        enum_check("source", JobSource),
        enum_check("seniority", Seniority, nullable=True),
        enum_check("work_mode", WorkMode, nullable=True),
        enum_check("description_completeness", DescriptionCompleteness, nullable=True),
        enum_check("extraction_status", ExtractionStatus),
    )

    user_id: Mapped[uuid.UUID] = fk("users.id")
    source: Mapped[str] = mapped_column(String(20))
    source_url: Mapped[str | None] = mapped_column(Text)
    external_id: Mapped[str | None] = mapped_column(String(200))
    file_key: Mapped[str | None] = mapped_column(String(500))
    company: Mapped[str | None] = mapped_column(String(200))
    title: Mapped[str | None] = mapped_column(String(300))
    seniority: Mapped[str | None] = mapped_column(String(20))
    location: Mapped[str | None] = mapped_column(String(300))
    work_mode: Mapped[str | None] = mapped_column(String(20))
    salary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    description_raw: Mapped[str] = mapped_column(Text)
    extracted: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ats_keywords: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    description_completeness: Mapped[str | None] = mapped_column(String(10))
    extraction_status: Mapped[str] = mapped_column(
        String(20), default=ExtractionStatus.PENDING.value
    )
    user_edited: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JobRequirement(TimestampedPk, Base):
    __tablename__ = "job_requirements"
    __table_args__ = (
        enum_check("category", RequirementCategory),
        enum_check("priority", RequirementPriority),
    )

    job_id: Mapped[uuid.UUID] = fk("jobs.id")
    requirement: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(20))
    priority: Mapped[str] = mapped_column(String(20))
    is_eliminatory: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # trecho da vaga que originou o requisito
    evidence: Mapped[str | None] = mapped_column(Text)
    user_edited: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
