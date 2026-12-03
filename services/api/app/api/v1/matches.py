"""Análise de aderência vaga x currículo (fase 6)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import func, select

from app.ai.provider import LLMProvider, ProviderError
from app.ai.runner import AIOutputError, BudgetExceededError
from app.api.deps import CurrentUser, DbSession, require_consent, require_csrf
from app.api.v1.resumes import _provider_or_none
from app.models import (
    AIRun,
    Job,
    JobRequirement,
    Match,
    MatchAssessmentSource,
    MatchRequirementAssessment,
    Resume,
    ResumeItem,
)
from app.models.enums import ConsentPurpose
from app.schemas.matches import (
    CriticalGapOut,
    DimensionOut,
    EvidenceOut,
    MatchIn,
    MatchOut,
    RequirementAssessmentOut,
    SourceRef,
    StrengthOut,
)
from app.services import jobs as job_svc
from app.services.matching import service as svc
from app.services.matching.scoring import WEIGHTS
from app.services.resumes import owned_resume

router = APIRouter(tags=["matches"])

NEEDS_AI = [Depends(require_csrf), Depends(require_consent(ConsentPurpose.AI_PROCESSING))]
Provider = Annotated[LLMProvider | None, Depends(_provider_or_none)]


def _job(db: DbSession, user: CurrentUser, job_id: uuid.UUID) -> Job:
    job = job_svc.owned_job(db, user, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Não encontrado.")
    return job


def _label(item: ResumeItem) -> str:
    if item.type == "summary":
        return "Resumo profissional"
    if item.type == "skill":
        return "Competências"
    parts = [item.role, item.company or item.institution]
    return " · ".join(p for p in parts if p) or "Item do currículo"


def match_out(db: DbSession, match: Match) -> MatchOut:
    rows = list(
        db.execute(
            select(MatchRequirementAssessment, JobRequirement)
            .join(
                JobRequirement, JobRequirement.id == MatchRequirementAssessment.job_requirement_id
            )
            .where(MatchRequirementAssessment.match_id == match.id)
        )
    )
    sources: dict[uuid.UUID, list[uuid.UUID]] = {}
    for s in db.scalars(
        select(MatchAssessmentSource).where(
            MatchAssessmentSource.assessment_id.in_([a.id for a, _ in rows])
        )
    ):
        sources.setdefault(s.assessment_id, []).append(s.resume_item_id)

    resume = db.get(Resume, match.resume_id)
    items = {
        i.id: i
        for i in db.scalars(select(ResumeItem).where(ResumeItem.resume_id == match.resume_id))
    }

    def refs(ids: list[Any]) -> list[SourceRef]:
        out = []
        for raw in ids:
            item = items.get(uuid.UUID(str(raw)))
            if item is not None:
                out.append(SourceRef(id=item.id, label=_label(item)))
        return out

    order = {"mandatory": 0, "preferred": 1, "bonus": 2}
    requirements = sorted(
        (
            RequirementAssessmentOut(
                job_requirement_id=req.id,
                requirement=req.requirement,
                category=req.category,
                priority=req.priority,
                is_eliminatory=req.is_eliminatory,
                status=a.status,
                rationale=a.rationale,
                sources=refs(sources.get(a.id, [])),
            )
            for a, req in rows
        ),
        key=lambda r: (order.get(r.priority, 3), r.requirement),
    )

    breakdown = match.score_breakdown or {}
    dimensions = [
        DimensionOut(
            key=key,
            label=d["label"],
            score=d["score"],
            weight=d["weight"],
            base_weight=d["base_weight"],
            justification=d.get("justification", ""),
            evidence=[
                EvidenceOut(text=e["text"], sources=refs(e["source_resume_item_ids"]))
                for e in d.get("evidence", [])
            ],
        )
        for key, d in sorted(
            (breakdown.get("dimensions") or {}).items(),
            # JSONB não guarda a ordem das chaves: volta para a ordem fixa da fórmula
            key=lambda kv: list(WEIGHTS).index(kv[0]) if kv[0] in WEIGHTS else len(WEIGHTS),
        )
    ]

    job = db.get(Job, match.job_id)
    newest_req = db.scalar(
        select(func.max(JobRequirement.updated_at)).where(JobRequirement.job_id == match.job_id)
    )
    newest_item = max((i.updated_at for i in items.values() if i.user_verified), default=None)
    stale = any(
        t is not None and t > match.created_at
        for t in (job.updated_at if job else None, newest_req, newest_item)
    )
    run = db.get(AIRun, match.ai_run_id) if match.ai_run_id else None

    return MatchOut(
        id=match.id,
        created_at=match.created_at,
        job_id=match.job_id,
        resume_id=match.resume_id,
        resume_title=resume.title if resume else "",
        overall_score=match.overall_score,
        base_score=breakdown.get("base_score", match.overall_score),
        penalty=breakdown.get("penalty", 0),
        eliminatory_cap=breakdown.get("eliminatory_cap", False),
        dimensions=dimensions,
        requirements=requirements,
        critical_gaps=[CriticalGapOut.model_validate(g) for g in match.critical_gaps],
        strengths=[
            StrengthOut(summary=s["summary"], sources=refs(s["source_resume_item_ids"]))
            for s in match.strengths
        ],
        improvement_opportunities=list(match.improvement_opportunities),
        questions_for_user=list(match.questions_for_user),
        explanation=match.explanation,
        limitations=(match.limitations or "").splitlines(),
        scoring_version=match.scoring_version,
        prompt_version=match.prompt_version,
        ai_simulated=bool(run and run.provider == "fake"),
        stale=stale,
    )


@router.post(
    "/jobs/{job_id}/match",
    status_code=status.HTTP_201_CREATED,
    response_model=MatchOut,
    dependencies=NEEDS_AI,
)
def run_match(
    job_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    provider: Provider,
    data: Annotated[MatchIn | None, Body()] = None,
) -> MatchOut:
    job = _job(db, user, job_id)
    resume_id = data.resume_id if data else None
    resume = owned_resume(db, user, resume_id) if resume_id else svc.default_resume(db, user)
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Envie e confirme seu currículo em Currículos antes da análise.",
        )
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="A IA ainda não está configurada neste ambiente (veja o README).",
        )
    try:
        match = svc.run_match(db, user=user, job=job, resume=resume, provider=provider)
    except svc.MatchError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except BudgetExceededError:
        db.commit()  # guarda o registro da tentativa
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Você atingiu o limite mensal de uso de IA.",
        ) from None
    except (ProviderError, AIOutputError):
        db.commit()  # guarda o registro da falha em ai_runs
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="A IA não conseguiu concluir a análise agora. Tente novamente.",
        ) from None
    return match_out(db, match)


@router.get("/jobs/{job_id}/match", response_model=MatchOut)
def get_match(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MatchOut:
    match = svc.latest_match(db, user, _job(db, user, job_id))
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Vaga ainda não analisada."
        )
    return match_out(db, match)
