from datetime import datetime

from pydantic import Field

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
