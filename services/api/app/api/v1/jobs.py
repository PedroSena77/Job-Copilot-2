"""Vagas importadas manualmente (fase 5): texto, arquivo ou link, extração e edição."""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import func

from app.api.deps import AppSettings, CurrentUser, DbSession, require_consent, require_csrf
from app.core.storage import FileStore, get_file_store
from app.models import Job, JobRequirement
from app.models.enums import ConsentPurpose, ExtractionStatus
from app.schemas.auth import MessageOut
from app.schemas.jobs import (
    ATSKeywordOut,
    JobDetailOut,
    JobListItemOut,
    JobOut,
    JobRequirementIn,
    JobRequirementOut,
    JobRequirementUpdate,
    JobTextIn,
    JobUpdate,
    JobUrlIn,
)
from app.services import jobs as svc
from app.services.fetch import Fetcher, FetchError, canonical_url, get_fetcher
from app.services.matching.service import latest_scores
from app.workers.dispatch import Dispatch, get_job_dispatcher

router = APIRouter(tags=["jobs"])

Store = Annotated[FileStore, Depends(get_file_store)]
Dispatcher = Annotated[Dispatch, Depends(get_job_dispatcher)]
UrlFetcher = Annotated[Fetcher, Depends(get_fetcher)]
NEEDS_AI = [Depends(require_csrf), Depends(require_consent(ConsentPurpose.AI_PROCESSING))]
NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Não encontrado.")


def _job(db: DbSession, user: CurrentUser, job_id: uuid.UUID) -> Job:
    job = svc.owned_job(db, user, job_id)
    if job is None:
        raise NOT_FOUND
    return job


def _requirement(db: DbSession, user: CurrentUser, req_id: uuid.UUID) -> JobRequirement:
    req = svc.owned_requirement(db, user, req_id)
    if req is None:
        raise NOT_FOUND
    return req


def _touch(db: DbSession, job_id: uuid.UUID) -> None:
    """Requisito mudou: a vaga conta como alterada (a análise anterior fica desatualizada)."""
    job = db.get(Job, job_id)
    if job is not None:
        job.updated_at = func.now()


def _detail(db: DbSession, job: Job) -> JobDetailOut:
    extracted = job.extracted or {}
    output = extracted.get("output") or {}
    return JobDetailOut(
        **JobOut.model_validate(job).model_dump(),
        description_raw=job.description_raw,
        requirements=[JobRequirementOut.model_validate(r) for r in svc.requirements_of(db, job)],
        ats_keywords=[ATSKeywordOut.model_validate(k) for k in job.ats_keywords or []],
        responsibilities=list(output.get("responsibilities", [])),
        red_flags=list(output.get("red_flags", [])),
        sector=output.get("sector"),
        error=extracted.get("error"),
        ai_simulated=extracted.get("provider") == "fake",
        ai_model=extracted.get("model"),
    )


def _accepted(db: DbSession, job: Job, dispatch: Dispatch, background: BackgroundTasks) -> JobOut:
    # Grava antes de enfileirar: a tarefa precisa encontrar a vaga no banco.
    db.commit()
    background.add_task(dispatch, job.id)
    return JobOut.model_validate(job)


def _duplicate(exc: svc.DuplicateJobError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"message": "Você já importou esta vaga.", "job_id": str(exc.job.id)},
    )


@router.get("/jobs", response_model=list[JobListItemOut])
def list_jobs(user: CurrentUser, db: DbSession) -> list[JobListItemOut]:
    scores = latest_scores(db, user)
    return [
        JobListItemOut(**JobOut.model_validate(j).model_dump(), match_score=scores.get(j.id))
        for j in svc.list_jobs(db, user)
    ]


@router.post(
    "/jobs/text",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobOut,
    dependencies=NEEDS_AI,
)
def import_text(
    data: JobTextIn,
    user: CurrentUser,
    db: DbSession,
    dispatch: Dispatcher,
    background: BackgroundTasks,
) -> JobOut:
    try:
        job = svc.create_from_text(db, user, text=data.text, source_url=data.source_url)
    except svc.DuplicateJobError as exc:
        raise _duplicate(exc) from None
    except svc.JobError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    return _accepted(db, job, dispatch, background)


@router.post(
    "/jobs/file",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobOut,
    dependencies=NEEDS_AI,
)
async def import_file(
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    store: Store,
    dispatch: Dispatcher,
    background: BackgroundTasks,
    file: Annotated[UploadFile, File(description="PDF ou DOCX")],
) -> JobOut:
    data = await file.read(settings.resume_max_bytes + 1)
    try:
        job = svc.create_from_file(db, user, data=data, store=store, settings=settings)
    except svc.DuplicateJobError as exc:
        raise _duplicate(exc) from None
    except svc.JobError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    return _accepted(db, job, dispatch, background)


@router.post(
    "/jobs/url",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobOut,
    dependencies=NEEDS_AI,
)
def import_url(
    data: JobUrlIn,
    user: CurrentUser,
    db: DbSession,
    fetcher: UrlFetcher,
    dispatch: Dispatcher,
    background: BackgroundTasks,
) -> JobOut:
    try:
        # Antes de abrir o link: vaga já importada não gera nova requisição ao site.
        svc.check_duplicate(db, user, url=canonical_url(data.url), text=None)
        fetched = fetcher.fetch_job(data.url)
        job = svc.create_from_fetched(db, user, fetched)
    except svc.DuplicateJobError as exc:
        raise _duplicate(exc) from None
    except (FetchError, svc.JobError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    return _accepted(db, job, dispatch, background)


@router.get("/jobs/{job_id}", response_model=JobDetailOut)
def get_job(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> JobDetailOut:
    return _detail(db, _job(db, user, job_id))


@router.patch("/jobs/{job_id}", response_model=JobDetailOut, dependencies=[Depends(require_csrf)])
def update_job(
    job_id: uuid.UUID, data: JobUpdate, user: CurrentUser, db: DbSession
) -> JobDetailOut:
    job = _job(db, user, job_id)
    for field, value in data.model_dump(mode="json", exclude_unset=True).items():
        setattr(job, field, value)
    job.user_edited = True
    db.flush()
    return _detail(db, job)


@router.post(
    "/jobs/{job_id}/extract",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobOut,
    dependencies=NEEDS_AI,
)
def reextract(
    job_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    dispatch: Dispatcher,
    background: BackgroundTasks,
) -> JobOut:
    job = _job(db, user, job_id)
    job.extraction_status = ExtractionStatus.PENDING.value
    job.extracted = None
    return _accepted(db, job, dispatch, background)


@router.delete("/jobs/{job_id}", response_model=MessageOut, dependencies=[Depends(require_csrf)])
def delete_job(job_id: uuid.UUID, user: CurrentUser, db: DbSession, store: Store) -> MessageOut:
    svc.delete_job(db, _job(db, user, job_id), store)
    return MessageOut(message="Vaga excluída.")


@router.post(
    "/jobs/{job_id}/requirements",
    status_code=status.HTTP_201_CREATED,
    response_model=JobRequirementOut,
    dependencies=[Depends(require_csrf)],
)
def add_requirement(
    job_id: uuid.UUID, data: JobRequirementIn, user: CurrentUser, db: DbSession
) -> JobRequirementOut:
    job = _job(db, user, job_id)
    req = JobRequirement(job_id=job.id, user_edited=True, **data.model_dump(mode="json"))
    db.add(req)
    _touch(db, job.id)
    db.flush()
    return JobRequirementOut.model_validate(req)


@router.patch(
    "/job-requirements/{req_id}",
    response_model=JobRequirementOut,
    dependencies=[Depends(require_csrf)],
)
def update_requirement(
    req_id: uuid.UUID, data: JobRequirementUpdate, user: CurrentUser, db: DbSession
) -> JobRequirementOut:
    req = _requirement(db, user, req_id)
    for field, value in data.model_dump(mode="json", exclude_unset=True).items():
        if value is not None or field == "evidence":
            setattr(req, field, value)
    req.user_edited = True
    _touch(db, req.job_id)
    db.flush()
    return JobRequirementOut.model_validate(req)


@router.delete(
    "/job-requirements/{req_id}", response_model=MessageOut, dependencies=[Depends(require_csrf)]
)
def delete_requirement(req_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageOut:
    req = _requirement(db, user, req_id)
    _touch(db, req.job_id)
    db.delete(req)
    db.flush()
    return MessageOut(message="Requisito excluído.")
