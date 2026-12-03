"""CV direcionado (fase 7a): geração verificada e revisão frase a frase."""

import uuid
from datetime import date
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, HTTPException, Response, status
from sqlalchemy import select

from app.ai.provider import LLMProvider, ProviderError
from app.ai.runner import AIOutputError, BudgetExceededError
from app.api.deps import CurrentUser, DbSession, require_consent, require_csrf
from app.api.v1.matches import _label
from app.api.v1.resumes import _provider_or_none
from app.core.storage import FileStore, get_file_store
from app.models import (
    AIRun,
    CVContact,
    Export,
    Job,
    Resume,
    ResumeItem,
    TailoredResume,
    TailoredResumeChange,
)
from app.models.enums import ConsentPurpose, ReviewStatus
from app.schemas.auth import MessageOut
from app.schemas.matches import SourceRef
from app.schemas.tailoring import (
    AnswerIn,
    AtsReportOut,
    AtsTermOut,
    BlockOut,
    ChangeOut,
    ExportIn,
    ExportOut,
    FlagOut,
    FormatCheckOut,
    KeywordUsedOut,
    QuestionOut,
    RejectedOut,
    ReviewCounts,
    ReviewIn,
    TailoredResumeOut,
    TailorIn,
)
from app.services import jobs as job_svc
from app.services.export import service as export_svc
from app.services.matching.service import default_resume
from app.services.resumes import owned_resume
from app.services.tailoring import service as svc
from app.services.tailoring.validator import FLAG_LABELS, REJECT_LABELS

router = APIRouter(tags=["tailoring"])

NEEDS_AI = [Depends(require_csrf), Depends(require_consent(ConsentPurpose.AI_PROCESSING))]
Provider = Annotated[LLMProvider | None, Depends(_provider_or_none)]
Store = Annotated[FileStore, Depends(get_file_store)]
NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Não encontrado.")


def _job(db: DbSession, user: CurrentUser, job_id: uuid.UUID) -> Job:
    job = job_svc.owned_job(db, user, job_id)
    if job is None:
        raise NOT_FOUND
    return job


def _tailored(db: DbSession, user: CurrentUser, tr_id: uuid.UUID) -> TailoredResume:
    tr = db.scalar(
        select(TailoredResume).where(TailoredResume.id == tr_id, TailoredResume.user_id == user.id)
    )
    if tr is None:
        raise NOT_FOUND
    return tr


def _period(item: ResumeItem) -> str:
    def fmt(d: date | None) -> str:
        return d.strftime("%m/%Y") if d else "?"

    if not item.start_date and not item.end_date and not item.is_current:
        return ""
    return f"{fmt(item.start_date)} - {'atual' if item.is_current else fmt(item.end_date)}"


def tailored_out(db: DbSession, tr: TailoredResume) -> TailoredResumeOut:
    content = tr.generated_content or {}
    changes = {c.id: c for c in svc.changes_of(db, tr)}
    sources = svc.sources_of(db, list(changes))
    items = {
        i.id: i
        for i in db.scalars(select(ResumeItem).where(ResumeItem.resume_id == tr.base_resume_id))
    }

    def refs(ids: list[uuid.UUID] | list[str]) -> list[SourceRef]:
        out = []
        for raw in ids:
            item = items.get(uuid.UUID(str(raw)))
            if item is not None:
                out.append(SourceRef(id=item.id, label=_label(item)))
        return out

    def change(cid: str | None) -> ChangeOut | None:
        c = changes.get(uuid.UUID(cid)) if cid else None
        if c is None:
            return None
        return ChangeOut(
            id=c.id,
            section=c.section,
            change_type=c.change_type,
            original_text=c.original_text,
            generated_text=c.generated_text,
            final_text=c.final_text,
            confidence=c.confidence,
            flags=[FlagOut(code=f, label=FLAG_LABELS.get(f, f)) for f in c.validation_flags],
            review_status=c.review_status,
            sources=refs(sources.get(c.id, [])),
        )

    def many(cids: list[str]) -> list[ChangeOut]:
        return [x for cid in cids if (x := change(cid)) is not None]

    def blocks(entries: list[dict[str, object]]) -> list[BlockOut]:
        out = []
        for b in entries:
            item = items.get(uuid.UUID(str(b["resume_item_id"])))
            if item is None:
                continue
            out.append(
                BlockOut(
                    resume_item_id=item.id,
                    title=item.role or "Sem título",
                    subtitle=" · ".join(
                        p
                        for p in (item.company or item.institution, _period(item), item.location)
                        if p
                    ),
                    changes=many([str(x) for x in b["change_ids"]]),  # type: ignore[attr-defined]
                )
            )
        return out

    all_changes = list(changes.values())
    questions = content.get("questions", [])
    newest_item = max((i.updated_at for i in items.values() if i.user_verified), default=None)
    job = db.get(Job, tr.job_id)
    stale = any(
        t is not None and t > tr.created_at for t in (newest_item, job.updated_at if job else None)
    )
    run = db.get(AIRun, tr.ai_run_id) if tr.ai_run_id else None
    resume = db.get(Resume, tr.base_resume_id)

    def count(state: str) -> int:
        return sum(c.review_status == state for c in all_changes)

    return TailoredResumeOut(
        id=tr.id,
        created_at=tr.created_at,
        job_id=tr.job_id,
        resume_id=tr.base_resume_id,
        resume_title=resume.title if resume else "",
        status=tr.status,
        headline=change(content.get("headline_id")),
        summary=many(content.get("summary_ids", [])),
        experiences=blocks(content.get("experiences", [])),
        skills=many(content.get("skills_ids", [])),
        projects=blocks(content.get("projects", [])),
        omitted=refs(content.get("omitted_experience_ids", [])),
        questions=[QuestionOut.model_validate(q) for q in questions],
        keywords_used=[
            KeywordUsedOut(term=k["term"], sources=refs(k["source_resume_item_ids"]))
            for k in content.get("keywords_used", [])
        ],
        changes_summary=list(content.get("changes_summary", [])),
        rejected=[
            RejectedOut(
                section=r["section"],
                text=r["text"],
                reason=REJECT_LABELS.get(r["reason"], r["reason"]),
            )
            for r in content.get("rejected", [])
        ],
        counts=ReviewCounts(
            pending=count(ReviewStatus.PENDING.value),
            approved=count(ReviewStatus.APPROVED.value),
            edited=count(ReviewStatus.EDITED.value),
            rejected=count(ReviewStatus.REJECTED.value),
            flagged_pending=sum(
                c.review_status == ReviewStatus.PENDING.value and bool(c.validation_flags)
                for c in all_changes
            ),
            open_questions=sum(q["status"] == "open" for q in questions),
        ),
        ats=_ats(tr.ats_report, refs),
        exports=[
            _export_out(e, tr)
            for e in db.scalars(
                select(Export)
                .where(Export.tailored_resume_id == tr.id)
                .order_by(Export.created_at.desc())
            )
        ],
        contact_ready=db.scalar(select(CVContact.id).where(CVContact.user_id == tr.user_id))
        is not None,
        ai_simulated=bool(run and run.provider == "fake"),
        prompt_version=tr.prompt_version,
        stale=stale,
    )


def _ats(report: dict[str, Any] | None, refs: Any) -> AtsReportOut | None:
    if not report:
        return None
    return AtsReportOut(
        available=report.get("available", False),
        reason=report.get("reason"),
        coverage=report.get("coverage"),
        present=report.get("present", 0),
        total=report.get("total", 0),
        terms=[
            AtsTermOut(
                term=t["term"],
                importance=t["importance"],
                category=t.get("category"),
                status=t["status"],
                mentions=t.get("mentions", 0),
                sources=refs(t.get("source_resume_item_ids", [])),
            )
            for t in report.get("terms", [])
        ],
        overused=list(report.get("overused", [])),
        format_checks={
            fmt: [FormatCheckOut.model_validate(c) for c in checks]
            for fmt, checks in (report.get("format_checks") or {}).items()
        },
        ats_check_version=report.get("ats_check_version", "v1"),
    )


def _export_out(export: Export, tr: TailoredResume) -> ExportOut:
    checks = ((tr.ats_report or {}).get("format_checks") or {}).get(export.format, [])
    name = (tr.approved_content or {}).get("file_name", f"Curriculo.{export.format}")
    stem = name.rsplit(".", 1)[0]
    return ExportOut(
        id=export.id,
        created_at=export.created_at,
        format=export.format,
        file_name=f"{stem}.{export.format}",
        format_checks=[FormatCheckOut.model_validate(c) for c in checks],
    )


def _error(exc: svc.TailoringError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/jobs/{job_id}/tailored-resume",
    status_code=status.HTTP_201_CREATED,
    response_model=TailoredResumeOut,
    dependencies=NEEDS_AI,
)
def generate(
    job_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    provider: Provider,
    data: Annotated[TailorIn | None, Body()] = None,
) -> TailoredResumeOut:
    job = _job(db, user, job_id)
    resume_id = data.resume_id if data else None
    resume = owned_resume(db, user, resume_id) if resume_id else default_resume(db, user)
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Envie e confirme seu currículo em Currículos antes.",
        )
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="A IA ainda não está configurada neste ambiente (veja o README).",
        )
    try:
        tr = svc.generate(db, user=user, job=job, resume=resume, provider=provider)
    except svc.TailoringError as exc:
        raise _error(exc) from None
    except BudgetExceededError:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Você atingiu o limite mensal de uso de IA.",
        ) from None
    except (ProviderError, AIOutputError):
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="A IA não conseguiu gerar o CV agora. Tente novamente.",
        ) from None
    return tailored_out(db, tr)


@router.get("/jobs/{job_id}/tailored-resume", response_model=TailoredResumeOut)
def get_tailored(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> TailoredResumeOut:
    tr = svc.latest_tailored(db, user, _job(db, user, job_id))
    if tr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ainda não há CV direcionado."
        )
    return tailored_out(db, tr)


@router.patch(
    "/tailored-changes/{change_id}",
    response_model=TailoredResumeOut,
    dependencies=[Depends(require_csrf)],
)
def review(
    change_id: uuid.UUID, data: ReviewIn, user: CurrentUser, db: DbSession
) -> TailoredResumeOut:
    change = db.get(TailoredResumeChange, change_id)
    if change is None:
        raise NOT_FOUND
    tr = _tailored(db, user, change.tailored_resume_id)
    try:
        svc.review_change(db, tr, change, action=data.action, final_text=data.final_text)
    except svc.TailoringError as exc:
        raise _error(exc) from None
    return tailored_out(db, tr)


@router.post(
    "/tailored-resumes/{tr_id}/approve-clean",
    response_model=TailoredResumeOut,
    dependencies=[Depends(require_csrf)],
)
def approve_clean(tr_id: uuid.UUID, user: CurrentUser, db: DbSession) -> TailoredResumeOut:
    tr = _tailored(db, user, tr_id)
    svc.approve_clean(db, tr)
    return tailored_out(db, tr)


@router.post(
    "/tailored-resumes/{tr_id}/questions/{question_id}",
    response_model=TailoredResumeOut,
    dependencies=[Depends(require_csrf)],
)
def answer(
    tr_id: uuid.UUID, question_id: str, data: AnswerIn, user: CurrentUser, db: DbSession
) -> TailoredResumeOut:
    tr = _tailored(db, user, tr_id)
    try:
        svc.answer_question(
            db, tr, question_id, answer=data.answer, kind=data.kind, dismiss=data.dismiss
        )
    except svc.TailoringError as exc:
        raise _error(exc) from None
    return tailored_out(db, tr)


@router.delete(
    "/tailored-resumes/{tr_id}", response_model=MessageOut, dependencies=[Depends(require_csrf)]
)
def delete_tailored(tr_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageOut:
    db.delete(_tailored(db, user, tr_id))
    db.flush()
    return MessageOut(message="CV direcionado excluído.")


@router.post(
    "/tailored-resumes/{tr_id}/exports",
    status_code=status.HTTP_201_CREATED,
    response_model=ExportOut,
    dependencies=[Depends(require_csrf)],
)
def export(
    tr_id: uuid.UUID, data: ExportIn, user: CurrentUser, db: DbSession, store: Store
) -> ExportOut:
    tr = _tailored(db, user, tr_id)
    try:
        result = export_svc.export_tailored(db, user=user, tr=tr, fmt=data.format, store=store)
    except export_svc.ExportError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    return _export_out(result.export, tr)


@router.get("/exports/{export_id}/download")
def download(export_id: uuid.UUID, user: CurrentUser, db: DbSession, store: Store) -> Response:
    export = db.scalar(select(Export).where(Export.id == export_id, Export.user_id == user.id))
    if export is None:
        raise NOT_FOUND
    if export.tailored_resume_id is not None:
        tr = db.get(TailoredResume, export.tailored_resume_id)
        assert tr is not None
        name = _export_out(export, tr).file_name
    else:  # carta de apresentação
        from app.api.v1.cover_letters import letter_export_out
        from app.models import CoverLetter

        letter = db.get(CoverLetter, export.cover_letter_id)
        if letter is None:
            raise NOT_FOUND
        name = letter_export_out(export, letter).file_name
    return Response(
        content=store.get(export.file_key),
        media_type=export_svc.MIME[export.format],
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}"
            ),
            "Cache-Control": "no-store",
        },
    )
