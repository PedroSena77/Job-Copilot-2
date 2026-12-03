"""Formato de saída do prompt extract-resume (docs/prompts/extract-resume.md)."""

from pydantic import BaseModel, ConfigDict, Field


class _Out(BaseModel):
    # Campos a mais vindos do modelo são ignorados; os previstos são validados.
    model_config = ConfigDict(extra="ignore")


class Experience(_Out):
    company: str | None = None
    role: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    location: str | None = None
    description: str | None = None
    bullets: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    measurable_results: list[str] = Field(default_factory=list)


class Education(_Out):
    institution: str | None = None
    degree: str | None = None
    field: str | None = None
    start_date: str | None = None
    end_date: str | None = None


class Certification(_Out):
    name: str
    issuer: str | None = None
    date: str | None = None


class Project(_Out):
    name: str
    description: str | None = None
    bullets: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class Language(_Out):
    language: str
    level: str | None = None


class ExtractResumeOutput(_Out):
    summary: str | None = None
    experiences: list[Experience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    missing_or_unclear: list[str] = Field(default_factory=list)
