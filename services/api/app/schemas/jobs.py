from datetime import datetime
from typing import Any

from pydantic import Field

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
