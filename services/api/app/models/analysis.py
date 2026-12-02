import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import JSONB, Base, Created, enum_check, fk
from app.models.enums import AssessmentStatus


class Match(Created, Base):
    """Análise de aderência. overall_score é calculado em código (docs/ai-rules.md)."""

    __tablename__ = "matches"
    __table_args__ = (
        CheckConstraint("overall_score BETWEEN 0 AND 100", name="overall_score_range"),
    )

    user_id: Mapped[uuid.UUID] = fk("users.id")
    job_id: Mapped[uuid.UUID] = fk("jobs.id")
    resume_id: Mapped[uuid.UUID] = fk("resumes.id")
    ai_run_id: Mapped[uuid.UUID | None] = fk("ai_runs.id", ondelete="SET NULL")
    overall_score: Mapped[int] = mapped_column(Integer)
    # {dimension: {score, weight, justification, evidence: [{text, source_resume_item_ids}]}}
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB)
    critical_gaps: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    strengths: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    improvement_opportunities: Mapped[list[Any]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    questions_for_user: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    explanation: Mapped[str | None] = mapped_column(Text)
    limitations: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(String(40))
    scoring_version: Mapped[str] = mapped_column(String(40))


class MatchRequirementAssessment(Created, Base):
    __tablename__ = "match_requirement_assessments"
    __table_args__ = (enum_check("status", AssessmentStatus),)

    match_id: Mapped[uuid.UUID] = fk("matches.id")
    job_requirement_id: Mapped[uuid.UUID] = fk("job_requirements.id")
    status: Mapped[str] = mapped_column(String(20))
    rationale: Mapped[str | None] = mapped_column(Text)


class MatchAssessmentSource(Base):
    """Evidência no CV para uma avaliação. NO ACTION no item do CV: não é possível apagar
    um item que sustenta uma análise sem apagar a análise (preserva rastreabilidade)."""

    __tablename__ = "match_assessment_sources"

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("match_requirement_assessments.id", ondelete="CASCADE"),
        primary_key=True,
    )
    resume_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("resume_items.id", ondelete="NO ACTION", deferrable=True, initially="DEFERRED"),
        primary_key=True,
        index=True,
    )
