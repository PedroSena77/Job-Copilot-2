"""Formato de saída do prompt match-job-resume (docs/prompts/match-job-resume.md)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AssessmentStatus


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class RequirementAssessment(_Out):
    job_requirement_id: str
    status: AssessmentStatus
    rationale: str = ""
    source_resume_item_ids: list[str] = Field(default_factory=list)


class Strength(_Out):
    summary: str = Field(min_length=1)
    source_resume_item_ids: list[str] = Field(default_factory=list)


class MatchAssessmentOutput(_Out):
    requirement_assessments: list[RequirementAssessment] = Field(default_factory=list)
    experience_justification: str = ""
    seniority_justification: str = ""
    sector_match: Literal["same", "adjacent", "different"] | None = None
    sector_justification: str = ""
    strengths: list[Strength] = Field(default_factory=list)
    improvement_opportunities: list[str] = Field(default_factory=list)
    questions_for_user: list[str] = Field(default_factory=list)
    explanation: str = ""
