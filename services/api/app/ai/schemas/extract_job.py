"""Formato de saída do prompt extract-job (docs/prompts/extract-job.md)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    DescriptionCompleteness,
    RequirementCategory,
    RequirementPriority,
    Seniority,
    WorkMode,
)


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Requirement(_Out):
    requirement: str = Field(min_length=1)
    category: RequirementCategory
    priority: RequirementPriority = RequirementPriority.PREFERRED
    is_eliminatory: bool = False
    evidence: str = ""

    @field_validator("evidence")
    @classmethod
    def _short_evidence(cls, value: str) -> str:
        return value[:200]


class ATSKeyword(_Out):
    term: str = Field(min_length=1)
    variants: list[str] = Field(default_factory=list)
    category: Literal[
        "tool", "technology", "certification", "methodology", "job_title", "language", "domain"
    ]
    importance: Literal["high", "medium", "low"] = "medium"
    occurrences: int = Field(default=1, ge=0)
    evidence: str = ""


class ExtractJobOutput(_Out):
    title: str | None = None
    company: str | None = None
    seniority: Seniority | None = None
    work_mode: WorkMode | None = None
    location: str | None = None
    salary: str | None = None
    posted_at: str | None = None
    requirements: list[Requirement] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    sector: str | None = None
    red_flags: list[str] = Field(default_factory=list)
    ats_keywords: list[ATSKeyword] = Field(default_factory=list)
    job_title_variants: list[str] = Field(default_factory=list)
    description_completeness: DescriptionCompleteness = DescriptionCompleteness.PARTIAL
