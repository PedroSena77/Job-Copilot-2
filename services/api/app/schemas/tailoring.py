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


class AtsTermOut(BaseModel):
    term: str
    importance: str
    category: str | None
    status: Literal["present", "evidenced", "not_evidenced"]
    mentions: int
    sources: list[SourceRef]


class FormatCheckOut(BaseModel):
    code: str
    label: str
    ok: bool
    detail: str = ""


class AtsReportOut(BaseModel):
    available: bool
    reason: str | None
    coverage: int | None
    present: int
    total: int
    terms: list[AtsTermOut]
    overused: list[str]
    format_checks: dict[str, list[FormatCheckOut]]
    ats_check_version: str


class ExportIn(Schema):
    format: Literal["docx", "pdf"]


class ExportOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    format: str
    file_name: str
    format_checks: list[FormatCheckOut]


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
    ats: AtsReportOut | None
    exports: list[ExportOut]
    contact_ready: bool  # dados de contato preenchidos em Configurações
    ai_simulated: bool
    prompt_version: str
    stale: bool


class LetterIn(Schema):
    resume_id: uuid.UUID | None = None


class LetterTextIn(Schema):
    text: str | None = Field(default=None, max_length=6000)


class LetterSentenceOut(BaseModel):
    id: str
    text: str
    original_text: str | None  # texto da IA, quando você editou
    kind: Literal["fact", "connective"]
    flags: list[FlagOut]
    review_status: str
    sources: list[SourceRef]


class LetterParagraphOut(BaseModel):
    sentences: list[LetterSentenceOut]


class CoverLetterOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    job_id: uuid.UUID
    resume_id: uuid.UUID
    status: str
    paragraphs: list[LetterParagraphOut]
    rejected: list[RejectedOut]
    questions: list[str]
    text: str  # como a carta sai hoje (texto final editado ou frases aprovadas)
    text_edited: bool
    text_flags: list[FlagOut]
    word_count: int
    pending: int
    flagged_pending: int
    exports: list[ExportOut]
    contact_ready: bool
    ai_simulated: bool
    prompt_version: str
    stale: bool
