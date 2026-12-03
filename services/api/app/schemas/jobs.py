from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import (
    DescriptionCompleteness,
    ExtractionStatus,
    JobSource,
    RequirementCategory,
    RequirementPriority,
    Seniority,
    WorkMode,
)
from app.schemas.common import ORMOut, Schema


class JobOut(ORMOut):
    source: JobSource
    external_id: str | None
    source_url: str | None
    company: str | None
    title: str | None
    seniority: Seniority | None
    location: str | None
    work_mode: WorkMode | None
    salary: dict[str, Any] | None
    description_completeness: DescriptionCompleteness | None
    extraction_status: ExtractionStatus
    user_edited: bool
    posted_at: datetime | None
    updated_at: datetime


class JobUpdate(Schema):
    """Edição dos campos extraídos pelo usuário (critério de aceite: tudo editável)."""

    company: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=300)
    seniority: Seniority | None = None
    location: str | None = Field(default=None, max_length=300)
    work_mode: WorkMode | None = None
    salary: dict[str, Any] | None = None


class JobRequirementIn(Schema):
    requirement: str = Field(min_length=1, max_length=500)
    category: RequirementCategory
    priority: RequirementPriority
    is_eliminatory: bool = False
    evidence: str | None = Field(default=None, max_length=500)


class JobRequirementOut(ORMOut):
    requirement: str
    category: RequirementCategory
    priority: RequirementPriority
    is_eliminatory: bool
    evidence: str | None
    user_edited: bool


class JobRequirementUpdate(Schema):
    requirement: str | None = Field(default=None, min_length=1, max_length=500)
    category: RequirementCategory | None = None
    priority: RequirementPriority | None = None
    is_eliminatory: bool | None = None
    evidence: str | None = Field(default=None, max_length=500)


class JobTextIn(Schema):
    text: str = Field(min_length=80, max_length=60_000)
    source_url: str | None = Field(default=None, max_length=2000)


class JobUrlIn(Schema):
    url: str = Field(min_length=8, max_length=2000)


class ATSKeywordOut(BaseModel):
    term: str
    variants: list[str] = []
    category: str
    importance: str
    occurrences: int = 1
    evidence: str = ""


class JobDetailOut(JobOut):
    description_raw: str
    requirements: list[JobRequirementOut]
    ats_keywords: list[ATSKeywordOut]
    responsibilities: list[str]
    red_flags: list[str]
    sector: str | None
    error: str | None
    ai_simulated: bool
    ai_model: str | None


class JobListItemOut(JobOut):
    match_score: int | None = None  # nota da análise mais recente, se houver
