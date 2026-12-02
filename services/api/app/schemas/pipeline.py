import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.models.enums import ApplicationEventType, ApplicationStatus
from app.schemas.common import ORMOut, Schema


class ApplicationCreate(Schema):
    job_id: uuid.UUID
    status: ApplicationStatus = ApplicationStatus.DISCOVERED
    apply_url: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=5000)


class ApplicationUpdate(Schema):
    status: ApplicationStatus | None = None
    applied_at: datetime | None = None
    next_action_at: datetime | None = None
    next_action_note: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=5000)


class ApplicationOut(ORMOut):
    job_id: uuid.UUID
    tailored_resume_id: uuid.UUID | None
    cover_letter_id: uuid.UUID | None
    status: ApplicationStatus
    apply_url: str | None
    applied_at: datetime | None
    next_action_at: datetime | None
    next_action_note: str | None
    notes: str | None
    updated_at: datetime


class ApplicationEventIn(Schema):
    event_type: ApplicationEventType
    occurred_at: datetime | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class ApplicationEventOut(ORMOut):
    application_id: uuid.UUID
    event_type: ApplicationEventType
    occurred_at: datetime
    payload: dict[str, Any]
