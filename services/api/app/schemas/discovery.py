import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AggregatorSource, SearchFrequency, Seniority, WorkMode
from app.schemas.common import ORMOut, Schema


class SavedSearchIn(Schema):
    name: str = Field(min_length=1, max_length=120)
    keywords: list[str] = Field(min_length=1, max_length=20)
    locations: list[str] = Field(default_factory=list, max_length=20)
    work_modes: list[WorkMode] = Field(default_factory=list)
    seniority: list[Seniority] = Field(default_factory=list)
    sources: list[AggregatorSource] = Field(default_factory=lambda: list(AggregatorSource))
    frequency: SearchFrequency = SearchFrequency.DAILY
    active: bool = True


class SavedSearchOut(ORMOut):
    name: str
    keywords: list[str]
    locations: list[str]
    work_modes: list[WorkMode]
    seniority: list[Seniority]
    sources: list[AggregatorSource]
    frequency: SearchFrequency
    active: bool
    last_run_at: datetime | None
    updated_at: datetime


class SavedSearchRunOut(BaseModel):
    search: SavedSearchOut
    new_discoveries: int


class CompanyFollowIn(Schema):
    url: str = Field(min_length=8, max_length=500)


class CompanyFollowOut(BaseModel):
    id: uuid.UUID
    ats: str
    board_token: str
    company_name: str | None
    status: str
    open_jobs: int


class DiscoveredJobOut(BaseModel):
    """Pré-relevância é do pré-filtro (sem IA); NUNCA é a nota de aderência."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID

    @field_validator("prefilter_score", mode="before")
    @classmethod
    def _int_score(cls, value: object) -> object:
        return None if value is None else int(value)  # type: ignore[call-overload]

    title: str
    company: str | None
    location: str | None
    work_mode: str | None
    source: str
    canonical_url: str
    snippet: str | None
    posted_at: datetime | None
    prefilter_score: int | None
    prefilter_reasons: list[str]
    low_confidence: bool
    status: str
    first_seen_at: datetime
    job_id: uuid.UUID | None
    search_name: str | None = None


class DiscoveryStatusOut(BaseModel):
    consent: bool
    searches: int
    follows: int
    companies_in_catalog: int
    open_jobs_in_catalog: int
    last_collected_at: datetime | None


class ImportOut(BaseModel):
    job_id: uuid.UUID
    created: bool
