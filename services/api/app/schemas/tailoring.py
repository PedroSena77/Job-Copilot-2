import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import Schema
from app.schemas.matches import SourceRef


class TailorIn(Schema):
    resume_id: uuid.UUID | None = None  # vazio = currículo base


class ReviewIn(Schema):
    action: Literal["approve", "reject", "edit"]
    final_text: str | None = Field(default=None, max_length=2000)


class AnswerIn(Schema):
    answer: str | None = Field(default=None, max_length=2000)
    kind: Literal["skill", "project", "certification", "language"] | None = None
    dismiss: bool = False


class FlagOut(BaseModel):
    code: str
    label: str


class ChangeOut(BaseModel):
    id: uuid.UUID
    section: str
    change_type: str
    original_text: str | None
    generated_text: str | None
    final_text: str | None
    confidence: str | None
    flags: list[FlagOut]
    review_status: str
    sources: list[SourceRef]


class BlockOut(BaseModel):
    """Uma experiência ou projeto: cargo, empresa e período vêm do item, nunca da IA."""

    resume_item_id: uuid.UUID
    title: str
    subtitle: str
    changes: list[ChangeOut]


class QuestionOut(BaseModel):
    id: str
    question: str
    related_requirement: str | None
    status: Literal["open", "answered", "dismissed"]
    item_id: uuid.UUID | None


class KeywordUsedOut(BaseModel):
    term: str
    sources: list[SourceRef]


class RejectedOut(BaseModel):
    section: str
    text: str
    reason: str


class ReviewCounts(BaseModel):
    pending: int
    approved: int
    edited: int
    rejected: int
    flagged_pending: int
    open_questions: int


class TailoredResumeOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    job_id: uuid.UUID
    resume_id: uuid.UUID
    resume_title: str
    status: str
    headline: ChangeOut | None
    summary: list[ChangeOut]
    experiences: list[BlockOut]
    skills: list[ChangeOut]
    projects: list[BlockOut]
    omitted: list[SourceRef]
    questions: list[QuestionOut]
    keywords_used: list[KeywordUsedOut]
    changes_summary: list[str]
    rejected: list[RejectedOut]
    counts: ReviewCounts
    ai_simulated: bool
    prompt_version: str
    stale: bool
