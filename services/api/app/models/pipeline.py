import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import JSONB, Base, Created, TimestampedPk, enum_check, fk
from app.models.enums import (
    ApplicationEventType,
    ApplicationStatus,
    NotificationChannel,
    NotificationType,
)


class Application(TimestampedPk, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id"),
        enum_check("status", ApplicationStatus),
    )

    user_id: Mapped[uuid.UUID] = fk("users.id")
    job_id: Mapped[uuid.UUID] = fk("jobs.id")
    tailored_resume_id: Mapped[uuid.UUID | None] = fk("tailored_resumes.id", ondelete="SET NULL")
    cover_letter_id: Mapped[uuid.UUID | None] = fk("cover_letters.id", ondelete="SET NULL")
    status: Mapped[str] = mapped_column(String(20), default=ApplicationStatus.DISCOVERED.value)
    apply_url: Mapped[str | None] = mapped_column(Text)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    next_action_note: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)


class ApplicationEvent(Created, Base):
    __tablename__ = "application_events"
    __table_args__ = (enum_check("event_type", ApplicationEventType),)

    application_id: Mapped[uuid.UUID] = fk("applications.id")
    event_type: Mapped[str] = mapped_column(String(30))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


class Notification(Created, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        enum_check("type", NotificationType),
        enum_check("channel", NotificationChannel),
    )

    user_id: Mapped[uuid.UUID] = fk("users.id")
    type: Mapped[str] = mapped_column(String(30))
    channel: Mapped[str] = mapped_column(String(10))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
