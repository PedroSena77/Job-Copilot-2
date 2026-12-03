import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import Schema


class MatchIn(Schema):
    resume_id: uuid.UUID | None = None  # vazio = currículo base


class SourceRef(BaseModel):
    """Item do CV que sustenta uma afirmação (para link na tela)."""

    id: uuid.UUID
    label: str


class EvidenceOut(BaseModel):
    text: str
    sources: list[SourceRef]


class DimensionOut(BaseModel):
    key: str
    label: str
    score: float | None
    weight: float
    base_weight: float
    justification: str
    evidence: list[EvidenceOut]


class RequirementAssessmentOut(BaseModel):
    job_requirement_id: uuid.UUID
    requirement: str
    category: str
    priority: str
    is_eliminatory: bool
    status: str
    rationale: str | None
    sources: list[SourceRef]


class CriticalGapOut(BaseModel):
    job_requirement_id: uuid.UUID
    requirement: str
    is_eliminatory: bool


class StrengthOut(BaseModel):
    summary: str
    sources: list[SourceRef]


class MatchOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    job_id: uuid.UUID
    resume_id: uuid.UUID
    resume_title: str
    overall_score: int
    base_score: float
    penalty: int
    eliminatory_cap: bool
    dimensions: list[DimensionOut]
    requirements: list[RequirementAssessmentOut]
    critical_gaps: list[CriticalGapOut]
    strengths: list[StrengthOut]
    improvement_opportunities: list[str]
    questions_for_user: list[str]
    explanation: str | None
    limitations: list[str]
    scoring_version: str
    prompt_version: str
    ai_simulated: bool
    stale: bool  # vaga ou currículo mudaram depois da análise
