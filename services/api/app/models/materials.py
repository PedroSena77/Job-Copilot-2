"""CV direcionado, carta de apresentação e exportações."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import JSONB, Base, Created, TimestampedPk, enum_check, fk
from app.models.enums import (
    ChangeType,
    Confidence,
    CoverLetterStatus,
    ExportFormat,
    ResumeSection,
    ReviewStatus,
    TailoredResumeStatus,
)


class TailoredResume(TimestampedPk, Base):
    __tablename__ = "tailored_resumes"
    __table_args__ = (enum_check("status", TailoredResumeStatus),)

    user_id: Mapped[uuid.UUID] = fk("users.id")
    base_resume_id: Mapped[uuid.UUID] = fk("resumes.id")
    job_id: Mapped[uuid.UUID] = fk("jobs.id")
    match_id: Mapped[uuid.UUID | None] = fk("matches.id", ondelete="SET NULL")
    ai_run_id: Mapped[uuid.UUID | None] = fk("ai_runs.id", ondelete="SET NULL")
    generated_content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    approved_content: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # {coverage, terms: [{term, status, source_resume_item_ids}], format_checks, ats_check_version}
    ats_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default=TailoredResumeStatus.DRAFT.value)
    prompt_version: Mapped[str] = mapped_column(String(40))


class TailoredResumeChange(TimestampedPk, Base):
    __tablename__ = "tailored_resume_changes"
    __table_args__ = (
        enum_check("section", ResumeSection),
        enum_check("change_type", ChangeType),
        enum_check("confidence", Confidence, nullable=True),
        enum_check("review_status", ReviewStatus),
    )

    tailored_resume_id: Mapped[uuid.UUID] = fk("tailored_resumes.id")
    section: Mapped[str] = mapped_column(String(20))
    change_type: Mapped[str] = mapped_column(String(20))
    order_index: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    original_text: Mapped[str | None] = mapped_column(Text)
    generated_text: Mapped[str | None] = mapped_column(Text)
    final_text: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[str | None] = mapped_column(String(10))
    validation_flags: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    ai_generated: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    review_status: Mapped[str] = mapped_column(String(20), default=ReviewStatus.PENDING.value)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TailoredChangeSource(Base):
    """Fonte(s) de cada frase gerada. NO ACTION no item do CV preserva a rastreabilidade."""

    __tablename__ = "tailored_change_sources"

    change_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tailored_resume_changes.id", ondelete="CASCADE"), primary_key=True
    )
    resume_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("resume_items.id", ondelete="NO ACTION", deferrable=True, initially="DEFERRED"),
        primary_key=True,
        index=True,
    )


class CoverLetter(TimestampedPk, Base):
    __tablename__ = "cover_letters"
    __table_args__ = (enum_check("status", CoverLetterStatus),)

    user_id: Mapped[uuid.UUID] = fk("users.id")
    job_id: Mapped[uuid.UUID] = fk("jobs.id")
    match_id: Mapped[uuid.UUID | None] = fk("matches.id", ondelete="SET NULL")
    tailored_resume_id: Mapped[uuid.UUID | None] = fk("tailored_resumes.id", ondelete="SET NULL")
    ai_run_id: Mapped[uuid.UUID | None] = fk("ai_runs.id", ondelete="SET NULL")
    # {"sentences": [{id, paragraph, text, kind, source_resume_item_ids, flags,
    #   review_status, final_text}], "rejected": [...], "questions": [...], "language": ...}
    generated_content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    final_text: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default=CoverLetterStatus.DRAFT.value)
    prompt_version: Mapped[str] = mapped_column(String(40))


class Export(Created, Base):
    __tablename__ = "exports"
    __table_args__ = (
        enum_check("format", ExportFormat),
        CheckConstraint(
            "(tailored_resume_id IS NOT NULL) <> (cover_letter_id IS NOT NULL)",
            name="exactly_one_target",
        ),
    )

    user_id: Mapped[uuid.UUID] = fk("users.id")
    tailored_resume_id: Mapped[uuid.UUID | None] = fk("tailored_resumes.id")
    cover_letter_id: Mapped[uuid.UUID | None] = fk("cover_letters.id")
    format: Mapped[str] = mapped_column(String(10))
    file_key: Mapped[str] = mapped_column(String(500))
