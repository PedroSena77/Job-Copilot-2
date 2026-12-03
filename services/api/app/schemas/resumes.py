import uuid
from datetime import date, datetime
from typing import Literal, Self

from pydantic import Field, model_validator

from app.models.enums import ResumeItemOrigin, ResumeItemType, ResumeStatus
from app.schemas.common import ORMOut, Schema


class ResumeOut(ORMOut):
    """Sem raw_text nem file_key: o texto completo do CV não sai pela API de listagem."""

    title: str
    mime_type: str | None
    status: ResumeStatus
    is_base: bool
    updated_at: datetime


class Bullet(Schema):
    id: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=1000)


class ResumeItemFields(Schema):
    company: str | None = Field(default=None, max_length=200)
    role: str | None = Field(default=None, max_length=200)
    institution: str | None = Field(default=None, max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    is_current: bool = False
    location: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    bullets: list[Bullet] = Field(default_factory=list, max_length=40)
    skills: list[str] = Field(default_factory=list, max_length=100)
    measurable_results: list[str] = Field(default_factory=list, max_length=40)

    @model_validator(mode="after")
    def dates_in_order(self) -> Self:
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date não pode ser anterior a start_date")
        if self.is_current and self.end_date:
            raise ValueError("item atual não tem end_date")
        return self


class ResumeItemCreate(ResumeItemFields):
    """Criação manual pelo usuário: origem sempre `user` e já verificado (definido no serviço)."""

    type: ResumeItemType


class ResumeItemUpdate(ResumeItemFields):
    user_verified: bool | None = None


class ResumeItemOut(ORMOut):
    resume_id: uuid.UUID
    type: ResumeItemType
    origin: ResumeItemOrigin
    order_index: int
    company: str | None
    role: str | None
    institution: str | None
    start_date: date | None
    end_date: date | None
    is_current: bool
    location: str | None
    description: str | None
    bullets: list[Bullet]
    skills: list[str]
    measurable_results: list[str]
    user_verified: bool
    updated_at: datetime


class ResumeUpdate(Schema):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    is_base: Literal[True] | None = None


class ResumeDetailOut(ResumeOut):
    """Detalhe para a tela de revisão. `error` explica falhas; `ai_simulated` avisa IA simulada."""

    items: list[ResumeItemOut]
    review_notes: list[str]
    error: str | None
    ai_simulated: bool
    ai_model: str | None


class AIStatusOut(Schema):
    configured: bool
    provider: str | None
    simulated: bool
