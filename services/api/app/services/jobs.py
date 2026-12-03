"""Vagas importadas pelo usuário (fase 5): texto, arquivo ou link → extração com IA → revisão."""

import re
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.provider import LLMProvider, NotConfiguredError, ProviderError
from app.ai.redaction import redact
from app.ai.runner import AIOutputError, BudgetExceededError, run_structured
from app.ai.schemas.extract_job import ExtractJobOutput
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.storage import FileStore, user_prefix
from app.models import Job, JobRequirement, User
from app.models.enums import AIPurpose, BoardDiscoveredVia, ExtractionStatus, JobSource
from app.services.discovery.catalog import register_from_url
from app.services.documents import MIME, DocumentError, detect_kind, extract_text
from app.services.fetch import FetchedJob, canonical_url

log = get_logger(__name__)

MIN_TEXT = 80
MAX_TEXT = 60_000


class JobError(Exception):
    """Mensagem pronta para a pessoa."""


class DuplicateJobError(Exception):
    def __init__(self, job: Job) -> None:
        super().__init__("duplicada")
        self.job = job


# --- Consultas ---


def owned_job(db: Session, user: User, job_id: uuid.UUID) -> Job | None:
    return db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user.id))


def owned_requirement(db: Session, user: User, req_id: uuid.UUID) -> JobRequirement | None:
    return db.scalar(
        select(JobRequirement)
        .join(Job, Job.id == JobRequirement.job_id)
        .where(JobRequirement.id == req_id, Job.user_id == user.id)
    )


def requirements_of(db: Session, job: Job) -> list[JobRequirement]:
    order = {"mandatory": 0, "preferred": 1, "bonus": 2}
    reqs = list(db.scalars(select(JobRequirement).where(JobRequirement.job_id == job.id)))
    return sorted(reqs, key=lambda r: (order.get(r.priority, 3), r.created_at))


def list_jobs(db: Session, user: User) -> list[Job]:
    return list(
        db.scalars(select(Job).where(Job.user_id == user.id).order_by(Job.created_at.desc()))
    )


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def check_duplicate(db: Session, user: User, *, url: str | None, text: str | None) -> None:
    if url:
        existing = db.scalar(select(Job).where(Job.user_id == user.id, Job.source_url == url))
        if existing:
            raise DuplicateJobError(existing)
    if text:
        existing = db.scalar(
            select(Job).where(Job.user_id == user.id, Job.description_raw == text).limit(1)
        )
        if existing:
            raise DuplicateJobError(existing)


# --- Criação ---


def _new_job(user: User, source: JobSource, text: str, **fields: Any) -> Job:
    text = text.strip()
    if len(text) < MIN_TEXT:
        raise JobError("O texto está curto demais para ser uma vaga. Cole a descrição completa.")
    return Job(
        id=uuid.uuid4(),
        user_id=user.id,
        source=source.value,
        description_raw=text[:MAX_TEXT],
        extraction_status=ExtractionStatus.PENDING.value,
        **fields,
    )


def create_from_text(db: Session, user: User, *, text: str, source_url: str | None) -> Job:
    url = None
    if source_url:  # só guardado como referência; o link não é aberto
        if urlsplit(source_url.strip()).scheme not in {"http", "https"}:
            raise JobError("O link da vaga deve começar com http:// ou https://.")
        url = canonical_url(source_url)
        register_from_url(db, url, BoardDiscoveredVia.MANUAL_URL)  # só lê o texto do link
    clean = _normalize_paste(text)
    check_duplicate(db, user, url=url, text=clean)
    job = _new_job(user, JobSource.MANUAL_TEXT, clean, source_url=url)
    db.add(job)
    db.flush()
    return job


def _normalize_paste(text: str) -> str:
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def create_from_file(
    db: Session,
    user: User,
    *,
    data: bytes,
    store: FileStore,
    settings: Settings,
) -> Job:
    if len(data) > settings.resume_max_bytes:
        mb = settings.resume_max_bytes // (1024 * 1024)
        raise JobError(f"O arquivo passa de {mb} MB.")
    try:
        kind = detect_kind(data)
        text = _normalize_paste(extract_text(data, kind))
    except DocumentError as exc:
        raise JobError(str(exc).replace("currículo", "arquivo da vaga")) from None
    check_duplicate(db, user, url=None, text=text)
    job = _new_job(user, JobSource.MANUAL_FILE, text)
    job.file_key = f"{user_prefix(user.id)}jobs/{job.id}.{kind}"
    store.put(job.file_key, data, MIME[kind])
    db.add(job)
    db.flush()
    return job


def create_from_fetched(db: Session, user: User, fetched: FetchedJob) -> Job:
    check_duplicate(db, user, url=fetched.url, text=None)
    # O catálogo cresce com links de Greenhouse/Lever que passam pelo app (docs/job-sources.md).
    register_from_url(db, fetched.url, BoardDiscoveredVia.MANUAL_URL)
    job = _new_job(
        user,
        JobSource(fetched.source),
        fetched.text,
        source_url=fetched.url,
        external_id=fetched.external_id,
    )
    db.add(job)
    db.flush()
    return job


# --- Extração ---


def process_job(db: Session, job_id: uuid.UUID, *, provider: LLMProvider | None) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise JobError("Vaga não encontrada.")
    user = db.get(User, job.user_id)
    assert user is not None
    job.extraction_status = ExtractionStatus.PENDING.value
    db.flush()
    try:
        if provider is None:
            raise NotConfiguredError
        result = run_structured(
            db,
            user=user,
            purpose=AIPurpose.EXTRACT_JOB,
            prompt_name="extract-job",
            variables={"JOB_TEXT": redact(job.description_raw)},
            schema=ExtractJobOutput,
            provider=provider,
            entity=("job", job.id),
        )
    except NotConfiguredError:
        return _fail(db, job, "A IA ainda não está configurada neste ambiente (veja o README).")
    except BudgetExceededError:
        return _fail(db, job, "Você atingiu o limite mensal de uso de IA.")
    except (ProviderError, AIOutputError):
        return _fail(db, job, "A IA não conseguiu ler a vaga agora. Tente novamente.")

    out: ExtractJobOutput = result.output
    if not job.user_edited:
        job.title = _cut(out.title, 300)
        job.company = _cut(out.company, 200)
        job.seniority = out.seniority.value if out.seniority else None
        job.work_mode = out.work_mode.value if out.work_mode else None
        job.location = _cut(out.location, 300)
        job.salary = {"raw": out.salary} if out.salary else None
        job.posted_at = _parse_posted(out.posted_at)
    job.ats_keywords = [k.model_dump(mode="json") for k in out.ats_keywords]
    job.description_completeness = out.description_completeness.value
    job.extracted = {
        "provider": provider.name,
        "model": provider.model,
        "prompt_version": result.prompt_version,
        "ai_run_id": str(result.run_id),
        "output": out.model_dump(mode="json"),
    }
    _replace_requirements(db, job, out)
    job.extraction_status = ExtractionStatus.READY.value
    db.flush()
    log.info("job_extracted", job_id=str(job.id), requirements=len(out.requirements))
    return job


def _cut(value: str | None, size: int) -> str | None:
    return value.strip()[:size] or None if value else None


def _parse_posted(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value[:10]).replace(tzinfo=UTC)
    except ValueError:
        return None


def _replace_requirements(db: Session, job: Job, out: ExtractJobOutput) -> None:
    """Troca os requisitos extraídos; os que o usuário criou ou editou ficam."""
    db.execute(
        delete(JobRequirement).where(
            JobRequirement.job_id == job.id, JobRequirement.user_edited.is_(False)
        )
    )
    kept = {
        _normalize(r.requirement).lower()
        for r in db.scalars(select(JobRequirement).where(JobRequirement.job_id == job.id))
    }
    for req in out.requirements:
        if _normalize(req.requirement).lower() in kept:
            continue
        db.add(
            JobRequirement(
                job_id=job.id,
                requirement=req.requirement[:500],
                category=req.category.value,
                priority=req.priority.value,
                is_eliminatory=req.is_eliminatory,
                evidence=req.evidence or None,
            )
        )


def _fail(db: Session, job: Job, message: str) -> Job:
    job.extraction_status = ExtractionStatus.FAILED.value
    job.extracted = {"error": message}
    db.flush()
    log.info("job_extraction_failed", job_id=str(job.id))
    return job


# --- Edição e exclusão ---


def delete_job(db: Session, job: Job, store: FileStore) -> None:
    if job.file_key:
        store.delete(job.file_key)
    db.delete(job)
    db.flush()
