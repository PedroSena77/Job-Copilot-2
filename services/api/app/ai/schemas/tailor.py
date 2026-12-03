"""Formato de saída do prompt tailor-resume (docs/prompts/tailor-resume.md)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Confidence = Literal["high", "medium", "low"]


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Sentence(_Out):
    text: str
    source_resume_item_ids: list[str] = Field(default_factory=list)


class Bullet(_Out):
    change_type: Literal["rewrite", "keep", "reorder"] = "keep"
    original_text: str | None = None
    generated_text: str
    source_resume_item_ids: list[str] = Field(default_factory=list)
    confidence: Confidence = "medium"


class ProjectBullet(_Out):
    generated_text: str
    source_resume_item_ids: list[str] = Field(default_factory=list)
    confidence: Confidence = "medium"


class Experience(_Out):
    source_resume_item_id: str
    bullets: list[Bullet] = Field(default_factory=list)


class Project(_Out):
    source_resume_item_id: str
    bullets: list[ProjectBullet] = Field(default_factory=list)


class Question(_Out):
    question: str = Field(min_length=1)
    related_requirement: str | None = None


class TailorResumeOutput(_Out):
    headline: Sentence | None = None
    summary: list[Sentence] = Field(default_factory=list)
    selected_experiences: list[Experience] = Field(default_factory=list)
    omitted_experience_ids: list[str] = Field(default_factory=list)
    skills: list[Sentence] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    needs_user_input: list[Question] = Field(default_factory=list)
    keywords_used: list[Sentence] = Field(default_factory=list)
    changes_summary: list[str] = Field(default_factory=list)
