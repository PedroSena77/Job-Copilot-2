"""Currículos: upload, extração com IA (fase 4) e revisão item a item pelo usuário."""

import re
import uuid
from datetime import date
from typing import Any

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.orm import Session

from app.ai.provider import LLMProvider, NotConfiguredError, ProviderError
from app.ai.redaction import redact
from app.ai.runner import AIOutputError, BudgetExceededError, run_structured
from app.ai.schemas.extract_resume import ExtractResumeOutput
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.storage import FileStore, user_prefix
from app.models import (
    Match,
    MatchAssessmentSource,
    MatchRequirementAssessment,
    Resume,
    ResumeItem,
    TailoredChangeSource,
    User,
)
from app.models.enums import AIPurpose, ResumeItemOrigin, ResumeItemType, ResumeStatus
from app.services.documents import MIME, DocumentError, detect_kind, extract_text

log = get_logger(__name__)


class ResumeError(Exception):
    """Mensagem pronta para a pessoa."""


class InUseError(Exception):
    pass


# --- Upload ---


def create_resume(
    db: Session,
    user: User,
    *,
    filename: str,
    data: bytes,
    title: str | None,
    store: FileStore,
    settings: Settings,
) -> Resume:
    if len(data) > settings.resume_max_bytes:
        mb = settings.resume_max_bytes // (1024 * 1024)
        raise ResumeError(f"O arquivo passa de {mb} MB. Envie uma versão menor.")
    try:
        kind = detect_kind(data)
    except DocumentError as exc:
        raise ResumeError(str(exc)) from None

    has_base = db.scalar(select(exists().where(Resume.user_id == user.id, Resume.is_base)))
    resume = Resume(
        id=uuid.uuid4(),
        user_id=user.id,
        title=(title or "").strip() or _title_from(filename),
        mime_type=MIME[kind],
        status=ResumeStatus.UPLOADED.value,
        is_base=not has_base,
    )
    resume.file_key = f"{user_prefix(user.id)}resumes/{resume.id}.{kind}"
    store.put(resume.file_key, data, MIME[kind])
    db.add(resume)
    db.flush()
    log.info("resume_uploaded", resume_id=str(resume.id), kind=kind, size=len(data))
    return resume


def _title_from(filename: str) -> str:
    stem = re.sub(r"\.(pdf|docx)$", "", filename.strip(), flags=re.IGNORECASE)
    return stem[:200] or "Meu currículo"


# --- Extração ---


def process_resume(
    db: Session, resume_id: uuid.UUID, *, provider: LLMProvider | None, store: FileStore
) -> Resume:
    """Lê o arquivo, mascara dados pessoais, extrai com IA e grava os itens para revisão."""
    resume = db.get(Resume, resume_id)
    if resume is None:
        raise ResumeError("Currículo não encontrado.")
    user = db.get(User, resume.user_id)
    assert user is not None
    resume.status = ResumeStatus.PARSING.value
    db.flush()

    try:
        if provider is None:
            raise NotConfiguredError
        kind = "pdf" if resume.mime_type == MIME["pdf"] else "docx"
        resume.raw_text = extract_text(store.get(resume.file_key or ""), kind)
        result = run_structured(
            db,
            user=user,
            purpose=AIPurpose.EXTRACT_RESUME,
            prompt_name="extract-resume",
            variables={"RESUME_TEXT_REDACTED": redact(resume.raw_text)},
            schema=ExtractResumeOutput,
            provider=provider,
            entity=("resume", resume.id),
        )
    except DocumentError as exc:
        return _fail(db, resume, str(exc))
    except NotConfiguredError:
        return _fail(db, resume, "A IA ainda não está configurada neste ambiente (veja o README).")
    except BudgetExceededError:
        return _fail(db, resume, "Você atingiu o limite mensal de uso de IA.")
    except (ProviderError, AIOutputError):
        return _fail(db, resume, "A IA não conseguiu ler o currículo agora. Tente novamente.")

    _replace_extracted_items(db, resume, result.output)
    resume.parsed = {
        "provider": provider.name,
        "model": provider.model,
        "prompt_version": result.prompt_version,
        "ai_run_id": str(result.run_id),
        "output": result.output.model_dump(mode="json"),
    }
    resume.status = ResumeStatus.NEEDS_REVIEW.value
    db.flush()
    log.info("resume_extracted", resume_id=str(resume.id))
    return resume


def _fail(db: Session, resume: Resume, message: str) -> Resume:
    resume.status = ResumeStatus.FAILED.value
    resume.parsed = {"error": message}
    db.flush()
    log.info("resume_extraction_failed", resume_id=str(resume.id))
    return resume


def _parse_date(value: str | None) -> tuple[date | None, bool]:
    """'2021-03' → 1º/03/2021; '2021' → 1º/01/2021; 'present' → atual."""
    if not value:
        return None, False
    value = value.strip().lower()
    if value in {"present", "atual", "presente", "current"}:
        return None, True
    match = re.fullmatch(r"(\d{4})(?:-(\d{1,2}))?(?:-\d{1,2})?", value)
    if not match:
        return None, False
    month = int(match.group(2) or 1)
    return (date(int(match.group(1)), month, 1) if 1 <= month <= 12 else None), False


def _bullets(texts: list[str]) -> list[dict[str, str]]:
    return [{"id": f"b{i + 1}", "text": t.strip()} for i, t in enumerate(texts) if t.strip()]


def _replace_extracted_items(db: Session, resume: Resume, out: ExtractResumeOutput) -> None:
    """Uma nova extração troca os itens extraídos ainda não confirmados.
    Itens confirmados ou criados pelo usuário são preservados."""
    db.execute(
        delete(ResumeItem).where(
            ResumeItem.resume_id == resume.id,
            ResumeItem.origin == ResumeItemOrigin.EXTRACTED.value,
            ResumeItem.user_verified.is_(False),
        )
    )
    order = db.scalar(
        select(func.coalesce(func.max(ResumeItem.order_index), -1)).where(
            ResumeItem.resume_id == resume.id
        )
    )
    rows: list[dict[str, Any]] = []
    if out.summary:
        rows.append({"type": ResumeItemType.SUMMARY, "description": out.summary})
    for exp in out.experiences:
        start, _ = _parse_date(exp.start_date)
        end, current = _parse_date(exp.end_date)
        rows.append(
            {
                "type": ResumeItemType.EXPERIENCE,
                "company": exp.company,
                "role": exp.role,
                "start_date": start,
                "end_date": end,
                "is_current": current,
                "location": exp.location,
                "description": exp.description,
                "bullets": _bullets(exp.bullets),
                "skills": exp.skills,
                "measurable_results": exp.measurable_results,
            }
        )
    for edu in out.education:
        start, _ = _parse_date(edu.start_date)
        end, current = _parse_date(edu.end_date)
        degree = " — ".join(p for p in (edu.degree, edu.field) if p) or None
        rows.append(
            {
                "type": ResumeItemType.EDUCATION,
                "institution": edu.institution,
                "role": degree,
                "start_date": start,
                "end_date": end,
                "is_current": current,
            }
        )
    for cert in out.certifications:
        when, _ = _parse_date(cert.date)
        rows.append(
            {
                "type": ResumeItemType.CERTIFICATION,
                "role": cert.name,
                "institution": cert.issuer,
                "start_date": when,
            }
        )
    for proj in out.projects:
        rows.append(
            {
                "type": ResumeItemType.PROJECT,
                "role": proj.name,
                "description": proj.description,
                "bullets": _bullets(proj.bullets),
                "skills": proj.skills,
            }
        )
    if out.skills:
        rows.append({"type": ResumeItemType.SKILL, "skills": list(dict.fromkeys(out.skills))})
    for lang in out.languages:
        rows.append(
            {"type": ResumeItemType.LANGUAGE, "role": lang.language, "description": lang.level}
        )

    kept = {_signature(i.type, vars(i)) for i in items_of(db, resume)}
    rows = [r for r in rows if _signature(r["type"].value, r) not in kept]
    for i, row in enumerate(rows, start=int(order or -1) + 1):
        kind = row.pop("type")
        db.add(
            ResumeItem(
                resume_id=resume.id,
                type=kind.value,
                origin=ResumeItemOrigin.EXTRACTED.value,
                order_index=i,
                user_verified=False,
                **row,
            )
        )
    db.flush()


def _signature(kind: str, data: dict[str, Any]) -> tuple[str, ...]:
    """Identifica o "mesmo" item entre leituras, para não duplicar o que já foi confirmado."""

    def norm(value: Any) -> str:
        return re.sub(r"\s+", " ", str(value or "")).strip().lower()[:120]

    skills = ",".join(sorted(norm(s) for s in data.get("skills") or []))
    return (
        kind,
        norm(data.get("company")),
        norm(data.get("role")),
        norm(data.get("institution")),
        norm(data.get("description")) if kind in {"summary", "language"} else "",
        skills if kind == "skill" else "",
    )


# --- Revisão ---


def owned_resume(db: Session, user: User, resume_id: uuid.UUID) -> Resume | None:
    return db.scalar(select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id))


def owned_item(db: Session, user: User, item_id: uuid.UUID) -> ResumeItem | None:
    return db.scalar(
        select(ResumeItem)
        .join(Resume, Resume.id == ResumeItem.resume_id)
        .where(ResumeItem.id == item_id, Resume.user_id == user.id)
    )


def items_of(db: Session, resume: Resume) -> list[ResumeItem]:
    return list(
        db.scalars(
            select(ResumeItem)
            .where(ResumeItem.resume_id == resume.id)
            .order_by(ResumeItem.order_index, ResumeItem.created_at)
        ).all()
    )


def _in_use(db: Session, item_ids: list[uuid.UUID]) -> bool:
    """Item que sustenta um CV direcionado não pode sumir (rastreabilidade das frases)."""
    if not item_ids:
        return False
    return bool(
        db.scalar(select(exists().where(TailoredChangeSource.resume_item_id.in_(item_ids))))
    )


def _drop_matches_citing(db: Session, item_ids: list[uuid.UUID]) -> int:
    """Análises que citam o item saem junto com ele (podem ser refeitas). Devolve quantas."""
    if not item_ids:
        return 0
    match_ids = list(
        db.scalars(
            select(MatchRequirementAssessment.match_id)
            .join(
                MatchAssessmentSource,
                MatchAssessmentSource.assessment_id == MatchRequirementAssessment.id,
            )
            .where(MatchAssessmentSource.resume_item_id.in_(item_ids))
            .distinct()
        )
    )
    if match_ids:
        db.execute(delete(Match).where(Match.id.in_(match_ids)))
        db.flush()
    return len(match_ids)


def delete_item(db: Session, item: ResumeItem) -> int:
    """Exclui o item; devolve quantas análises de aderência foram removidas junto."""
    if _in_use(db, [item.id]):
        raise InUseError
    dropped = _drop_matches_citing(db, [item.id])
    db.delete(item)
    db.flush()
    return dropped


def confirm_all(db: Session, resume: Resume) -> None:
    db.execute(
        update(ResumeItem).where(ResumeItem.resume_id == resume.id).values(user_verified=True)
    )
    resume.status = ResumeStatus.READY.value
    db.flush()


def set_base(db: Session, user: User, resume: Resume) -> None:
    db.execute(update(Resume).where(Resume.user_id == user.id).values(is_base=False))
    db.flush()
    resume.is_base = True
    db.flush()


def delete_resume(db: Session, user: User, resume: Resume, store: FileStore) -> None:
    ids = [i.id for i in items_of(db, resume)]
    if _in_use(db, ids):
        raise InUseError
    _drop_matches_citing(db, ids)
    if resume.file_key:
        store.delete(resume.file_key)
    was_base = resume.is_base
    db.delete(resume)
    db.flush()
    if was_base:  # promove o mais recente a base, se houver
        newest = db.scalar(
            select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc())
        )
        if newest is not None:
            newest.is_base = True
            db.flush()
