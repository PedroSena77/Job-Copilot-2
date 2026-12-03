"""Roda a análise: monta a entrada, chama a IA, valida as fontes e calcula o score em código."""

import json
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.ai.provider import LLMProvider
from app.ai.redaction import redact
from app.ai.runner import run_structured
from app.ai.schemas.match import MatchAssessmentOutput
from app.core.logging import get_logger
from app.models import (
    Job,
    JobRequirement,
    Match,
    MatchAssessmentSource,
    MatchRequirementAssessment,
    Profile,
    Resume,
    ResumeItem,
    User,
)
from app.models.enums import AIPurpose, ExtractionStatus
from app.services.jobs import requirements_of
from app.services.matching.scoring import (
    CATEGORY_DIMENSION,
    AssessedRequirement,
    ScoreResult,
    compute_score,
)

log = get_logger(__name__)

STATUS_LABELS = {
    "evidenced": "atende",
    "partial": "atende em parte",
    "missing": "não atende",
    "not_assessable": "não avaliável",
}


class MatchError(Exception):
    """Mensagem pronta para a pessoa."""


@dataclass(frozen=True)
class _Validated:
    status: str
    rationale: str
    sources: list[uuid.UUID]


# --- Entrada para a IA ---


def _period(item: ResumeItem) -> str:
    def fmt(d: date | None) -> str:
        return d.strftime("%Y-%m") if d else "?"

    if not item.start_date and not item.end_date and not item.is_current:
        return ""
    return f"{fmt(item.start_date)} a {'atual' if item.is_current else fmt(item.end_date)}"


def _item_payload(short_id: str, item: ResumeItem) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": short_id,
        "type": item.type,
        "role": item.role,
        "company": item.company,
        "institution": item.institution,
        "period": _period(item),
        "description": redact(item.description) if item.description else None,
        "bullets": [redact(str(b.get("text", ""))) for b in item.bullets or []],
        "skills": list(item.skills or []),
    }
    return {k: v for k, v in data.items() if v not in (None, "", [])}


def _job_context(job: Job) -> dict[str, Any]:
    output = (job.extracted or {}).get("output") or {}
    data = {
        "title": job.title,
        "company": job.company,
        "seniority": job.seniority,
        "work_mode": job.work_mode,
        "location": job.location,
        "sector": output.get("sector"),
        "responsibilities": list(output.get("responsibilities") or [])[:12],
    }
    return {k: v for k, v in data.items() if v not in (None, "", [])}


def verified_items(db: Session, resume: Resume) -> list[ResumeItem]:
    return list(
        db.scalars(
            select(ResumeItem)
            .where(ResumeItem.resume_id == resume.id, ResumeItem.user_verified.is_(True))
            .order_by(ResumeItem.order_index, ResumeItem.created_at)
        )
    )


def default_resume(db: Session, user: User) -> Resume | None:
    return db.scalar(
        select(Resume).where(Resume.user_id == user.id, Resume.is_base.is_(True)).limit(1)
    )


# --- Validação da saída ---


def _validate(
    output: MatchAssessmentOutput,
    req_ids: dict[str, JobRequirement],
    item_ids: dict[str, ResumeItem],
) -> dict[uuid.UUID, _Validated]:
    """Descarta ids inventados; sem fonte válida, "atende" vira "não atende"."""
    result: dict[uuid.UUID, _Validated] = {}
    for a in output.requirement_assessments:
        req = req_ids.get(a.job_requirement_id)
        if req is None or req.id in result:
            continue
        sources = list(
            dict.fromkeys(item_ids[s].id for s in a.source_resume_item_ids if s in item_ids)
        )
        status, rationale = a.status.value, a.rationale.strip()
        if status in {"evidenced", "partial"} and not sources:
            status = "missing"
            rationale = (rationale + " " if rationale else "") + "(Sem evidência válida no CV.)"
        if status in {"missing", "not_assessable"}:
            sources = []
        result[req.id] = _Validated(status, rationale, sources)
    for req in req_ids.values():
        if req.id not in result:
            result[req.id] = _Validated("not_assessable", "A IA não avaliou este requisito.", [])
    return result


# --- Execução ---


def run_match(
    db: Session,
    *,
    user: User,
    job: Job,
    resume: Resume,
    provider: LLMProvider,
) -> Match:
    if job.extraction_status != ExtractionStatus.READY.value:
        raise MatchError("A vaga ainda não foi lida. Espere a leitura terminar.")
    requirements = requirements_of(db, job)
    if not requirements:
        raise MatchError(
            "A vaga não tem requisitos para comparar. Adicione os requisitos na tela da vaga."
        )
    items = verified_items(db, resume)
    if not items:
        raise MatchError(
            "Confirme os itens do seu currículo antes da análise: só itens confirmados contam."
        )

    req_ids = {f"req-{i}": r for i, r in enumerate(requirements, 1)}
    item_ids = {f"cv-{i}": it for i, it in enumerate(items, 1)}
    variables = {
        "JOB_REQUIREMENTS_WITH_IDS": json.dumps(
            [
                {
                    "id": sid,
                    "requirement": r.requirement,
                    "category": r.category,
                    "priority": r.priority,
                    "is_eliminatory": r.is_eliminatory,
                }
                for sid, r in req_ids.items()
            ],
            ensure_ascii=False,
            indent=1,
        ),
        "JOB_SUMMARY_SECTOR_RESPONSIBILITIES": json.dumps(
            _job_context(job), ensure_ascii=False, indent=1
        ),
        "VERIFIED_RESUME_ITEMS_WITH_IDS": json.dumps(
            [_item_payload(sid, it) for sid, it in item_ids.items()], ensure_ascii=False, indent=1
        ),
    }
    result = run_structured(
        db,
        user=user,
        purpose=AIPurpose.MATCH,
        prompt_name="match-job-resume",
        variables=variables,
        schema=MatchAssessmentOutput,
        provider=provider,
        entity=("job", job.id),
    )
    out: MatchAssessmentOutput = result.output
    validated = _validate(out, req_ids, item_ids)

    profile = db.scalar(select(Profile).where(Profile.user_id == user.id))
    assessed = [
        AssessedRequirement(
            id=str(r.id),
            requirement=r.requirement,
            category=r.category,
            priority=r.priority,
            is_eliminatory=r.is_eliminatory,
            status=validated[r.id].status,
        )
        for r in requirements
    ]
    score = compute_score(
        assessed,
        candidate_seniority=profile.seniority if profile else None,
        job_seniority=job.seniority,
        job_work_mode=job.work_mode,
        job_location=job.location,
        accepted_work_modes=list(profile.work_modes) if profile else [],
        accepted_locations=list(profile.locations) if profile else [],
        sector_match=out.sector_match,
    )

    # Uma análise por vaga x currículo: a nova substitui a anterior.
    db.execute(
        delete(Match).where(
            Match.user_id == user.id, Match.job_id == job.id, Match.resume_id == resume.id
        )
    )
    match = Match(
        id=uuid.uuid4(),
        user_id=user.id,
        job_id=job.id,
        resume_id=resume.id,
        ai_run_id=result.run_id,
        overall_score=score.overall,
        score_breakdown=_breakdown(score, out, requirements, validated),
        critical_gaps=[
            {
                "job_requirement_id": g.id,
                "requirement": g.requirement,
                "is_eliminatory": g.is_eliminatory,
            }
            for g in score.critical_gaps
        ],
        strengths=[
            {"summary": s.summary, "source_resume_item_ids": [str(i) for i in ids]}
            for s in out.strengths
            if (ids := [item_ids[x].id for x in s.source_resume_item_ids if x in item_ids])
        ],
        improvement_opportunities=out.improvement_opportunities[:8],
        questions_for_user=out.questions_for_user[:8],
        explanation=out.explanation or None,
        limitations="\n".join(score.limitations) or None,
        prompt_version=result.prompt_version,
        scoring_version=score.scoring_version,
    )
    db.add(match)
    db.flush()
    for req in requirements:
        v = validated[req.id]
        row = MatchRequirementAssessment(
            match_id=match.id, job_requirement_id=req.id, status=v.status, rationale=v.rationale
        )
        db.add(row)
        db.flush()
        for source in v.sources:
            db.add(MatchAssessmentSource(assessment_id=row.id, resume_item_id=source))
    db.flush()
    log.info("match_done", job_id=str(job.id), score=score.overall)
    return match


def _breakdown(
    score: ScoreResult,
    out: MatchAssessmentOutput,
    requirements: list[JobRequirement],
    validated: dict[uuid.UUID, _Validated],
) -> dict[str, Any]:
    by_dimension: dict[str, list[JobRequirement]] = {}
    for req in requirements:
        key = CATEGORY_DIMENSION.get(req.category)
        if key:
            by_dimension.setdefault(key, []).append(req)

    extra = {
        "experience": out.experience_justification,
        "seniority": out.seniority_justification,
        "sector": out.sector_justification,
    }
    dimensions: dict[str, Any] = {}
    for dim in score.dimensions:
        reqs = by_dimension.get(dim.key, [])
        rated = [r for r in reqs if validated[r.id].status != "not_assessable"]
        hits = sum(validated[r.id].status == "evidenced" for r in rated)
        parts = [f"{hits} de {len(rated)} requisito(s) atendido(s)." if rated else "", dim.note]
        parts.append(extra.get(dim.key, ""))
        dimensions[dim.key] = {
            "label": dim.label,
            "score": None if dim.score is None else round(dim.score, 1),
            "weight": round(dim.weight, 4),
            "base_weight": dim.base_weight,
            "justification": " ".join(p.strip() for p in parts if p and p.strip()),
            "evidence": [
                {
                    "text": f"{r.requirement} — {STATUS_LABELS[validated[r.id].status]}",
                    "source_resume_item_ids": [str(i) for i in validated[r.id].sources],
                }
                for r in reqs
                if validated[r.id].sources
            ],
        }
    return {
        "dimensions": dimensions,
        "base_score": round(score.base, 1),
        "penalty": score.penalty,
        "eliminatory_cap": score.eliminatory_cap,
    }


# --- Consultas ---


def latest_match(db: Session, user: User, job: Job) -> Match | None:
    return db.scalar(
        select(Match)
        .where(Match.user_id == user.id, Match.job_id == job.id)
        .order_by(Match.created_at.desc())
        .limit(1)
    )


def latest_scores(db: Session, user: User) -> dict[uuid.UUID, int]:
    newest = (
        select(Match.job_id, func.max(Match.created_at).label("at"))
        .where(Match.user_id == user.id)
        .group_by(Match.job_id)
        .subquery()
    )
    rows = db.execute(
        select(Match.job_id, Match.overall_score).join(
            newest, (Match.job_id == newest.c.job_id) & (Match.created_at == newest.c.at)
        )
    )
    return {job_id: score for job_id, score in rows}
