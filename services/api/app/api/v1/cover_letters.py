"""Carta de apresentação (fase 7c): geração verificada, revisão e exportação."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import select

from app.ai.provider import LLMProvider, ProviderError
from app.ai.runner import AIOutputError, BudgetExceededError
from app.api.deps import CurrentUser, DbSession, require_consent, require_csrf
from app.api.v1.matches import _label
from app.api.v1.resumes import _provider_or_none
from app.core.storage import FileStore, get_file_store
from app.models import AIRun, CoverLetter, CVContact, Export, Job, ResumeItem
from app.models.enums import ConsentPurpose, ReviewStatus
from app.schemas.auth import MessageOut
from app.schemas.matches import SourceRef
from app.schemas.tailoring import (
    CoverLetterOut,
    ExportIn,
    ExportOut,
    FlagOut,
    FormatCheckOut,
    LetterIn,
    LetterParagraphOut,
    LetterSentenceOut,
    LetterTextIn,
    RejectedOut,
    ReviewIn,
)
from app.services import jobs as job_svc
from app.services.matching.service import default_resume
from app.services.resumes import owned_resume
from app.services.tailoring import cover_letter as svc
from app.services.tailoring.validator import FLAG_LABELS, REJECT_LABELS

router = APIRouter(tags=["cover-letters"])

NEEDS_AI = [Depends(require_csrf), Depends(require_consent(ConsentPurpose.AI_PROCESSING))]
Provider = Annotated[LLMProvider | None, Depends(_provider_or_none)]
Store = Annotated[FileStore, Depends(get_file_store)]
NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Não encontrado.")
LABELS = FLAG_LABELS | svc.LETTER_FLAG_LABELS
REASONS = REJECT_LABELS | {"salary": "fala de salário (fica fora da carta)"}


def _job(db: DbSession, user: CurrentUser, job_id: uuid.UUID) -> Job:
    job = job_svc.owned_job(db, user, job_id)
    if job is None:
        raise NOT_FOUND
    return job


def _letter(db: DbSession, user: CurrentUser, letter_id: uuid.UUID) -> CoverLetter:
    letter = db.scalar(
        select(CoverLetter).where(CoverLetter.id == letter_id, CoverLetter.user_id == user.id)
    )
    if letter is None:
        raise NOT_FOUND
    return letter


def _flags(codes: list[str]) -> list[FlagOut]:
    return [FlagOut(code=c, label=LABELS.get(c, c)) for c in codes]


def letter_export_out(export: Export, letter: CoverLetter) -> ExportOut:
    meta = (letter.generated_content.get("exports") or {}).get(str(export.id), {})
    return ExportOut(
        id=export.id,
        created_at=export.created_at,
        format=export.format,
        file_name=meta.get("file_name", f"Carta.{export.format}"),
        format_checks=[FormatCheckOut.model_validate(c) for c in meta.get("checks", [])],
    )


def letter_out(db: DbSession, letter: CoverLetter) -> CoverLetterOut:
    content: dict[str, Any] = letter.generated_content
    resume_id = uuid.UUID(content["resume_id"])
    items = {
        i.id: i for i in db.scalars(select(ResumeItem).where(ResumeItem.resume_id == resume_id))
    }

    def refs(ids: list[str]) -> list[SourceRef]:
        return [
            SourceRef(id=item.id, label=_label(item))
            for raw in ids
            if (item := items.get(uuid.UUID(raw))) is not None
        ]

    paragraphs: dict[int, list[LetterSentenceOut]] = {}
    sentences = content.get("sentences", [])
    for s in sentences:
        paragraphs.setdefault(s["paragraph"], []).append(
            LetterSentenceOut(
                id=s["id"],
                text=s["final_text"] or s["text"],
                original_text=s["text"] if s["final_text"] else None,
                kind=s["kind"],
                flags=_flags(s["flags"]),
                review_status=s["review_status"],
                sources=refs(s["source_resume_item_ids"]),
            )
        )
    job = db.get(Job, letter.job_id)
    newest_item = max((i.updated_at for i in items.values() if i.user_verified), default=None)
    stale = any(
        t is not None and t > letter.created_at
        for t in (newest_item, job.updated_at if job else None)
    )
    run = db.get(AIRun, letter.ai_run_id) if letter.ai_run_id else None
    pending = [s for s in sentences if s["review_status"] == ReviewStatus.PENDING.value]
    return CoverLetterOut(
        id=letter.id,
        created_at=letter.created_at,
        job_id=letter.job_id,
        resume_id=resume_id,
        status=letter.status,
        paragraphs=[LetterParagraphOut(sentences=v) for _, v in sorted(paragraphs.items())],
        rejected=[
            RejectedOut(
                section="letter", text=r["text"], reason=REASONS.get(r["reason"], r["reason"])
            )
            for r in content.get("rejected", [])
        ],
        questions=list(content.get("questions", [])),
        text=svc.letter_text(letter) or svc.assembled_text(content, approved_only=False),
        text_edited=letter.final_text is not None,
        text_flags=_flags(content.get("final_flags", []) if letter.final_text else []),
        word_count=svc.word_count(letter),
        pending=len(pending),
        flagged_pending=sum(bool(s["flags"]) for s in pending),
        exports=[
            letter_export_out(e, letter)
            for e in db.scalars(
                select(Export)
                .where(Export.cover_letter_id == letter.id)
                .order_by(Export.created_at.desc())
            )
        ],
        contact_ready=db.scalar(select(CVContact.id).where(CVContact.user_id == letter.user_id))
        is not None,
        ai_simulated=bool(run and run.provider == "fake"),
        prompt_version=letter.prompt_version,
        stale=stale,
    )


def _bad(exc: svc.LetterError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/jobs/{job_id}/cover-letter",
    status_code=status.HTTP_201_CREATED,
    response_model=CoverLetterOut,
    dependencies=NEEDS_AI,
)
def generate(
    job_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    provider: Provider,
    data: Annotated[LetterIn | None, Body()] = None,
) -> CoverLetterOut:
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
        letter = svc.generate(db, user=user, job=job, resume=resume, provider=provider)
    except svc.LetterError as exc:
        raise _bad(exc) from None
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
            detail="A IA não conseguiu escrever a carta agora. Tente novamente.",
        ) from None
    return letter_out(db, letter)


@router.get("/jobs/{job_id}/cover-letter", response_model=CoverLetterOut)
def get_letter(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> CoverLetterOut:
    letter = svc.latest_letter(db, user, _job(db, user, job_id))
    if letter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ainda não há carta.")
    return letter_out(db, letter)


@router.patch(
    "/cover-letters/{letter_id}/sentences/{sentence_id}",
    response_model=CoverLetterOut,
    dependencies=[Depends(require_csrf)],
)
def review(
    letter_id: uuid.UUID, sentence_id: str, data: ReviewIn, user: CurrentUser, db: DbSession
) -> CoverLetterOut:
    letter = _letter(db, user, letter_id)
    try:
        svc.review_sentence(db, letter, sentence_id, action=data.action, final_text=data.final_text)
    except svc.LetterError as exc:
        raise _bad(exc) from None
    return letter_out(db, letter)


@router.post(
    "/cover-letters/{letter_id}/approve-clean",
    response_model=CoverLetterOut,
    dependencies=[Depends(require_csrf)],
)
def approve_clean(letter_id: uuid.UUID, user: CurrentUser, db: DbSession) -> CoverLetterOut:
    letter = _letter(db, user, letter_id)
    svc.approve_clean(db, letter)
    return letter_out(db, letter)


@router.put(
    "/cover-letters/{letter_id}/text",
    response_model=CoverLetterOut,
    dependencies=[Depends(require_csrf)],
)
def set_text(
    letter_id: uuid.UUID, data: LetterTextIn, user: CurrentUser, db: DbSession
) -> CoverLetterOut:
    letter = _letter(db, user, letter_id)
    try:
        svc.set_final_text(db, letter, data.text)
    except svc.LetterError as exc:
        raise _bad(exc) from None
    return letter_out(db, letter)


@router.post(
    "/cover-letters/{letter_id}/exports",
    status_code=status.HTTP_201_CREATED,
    response_model=ExportOut,
    dependencies=[Depends(require_csrf)],
)
def export(
    letter_id: uuid.UUID, data: ExportIn, user: CurrentUser, db: DbSession, store: Store
) -> ExportOut:
    letter = _letter(db, user, letter_id)
    try:
        exported, _, _ = svc.export_letter(
            db, user=user, letter=letter, fmt=data.format, store=store
        )
    except svc.LetterError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    return letter_export_out(exported, letter)


@router.delete(
    "/cover-letters/{letter_id}", response_model=MessageOut, dependencies=[Depends(require_csrf)]
)
def delete_letter(letter_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageOut:
    db.delete(_letter(db, user, letter_id))
    db.flush()
    return MessageOut(message="Carta excluída.")
