import uuid
from datetime import UTC, datetime

from app.ai.provider import NotConfiguredError, get_llm_provider
from app.core.storage import get_file_store
from app.db.session import get_sessionmaker
from app.services.discovery import catalog, prefilter
from app.services.discovery.ats_clients import get_ats_client
from app.services.discovery.service import expire_old
from app.services.jobs import process_job
from app.services.resumes import process_resume
from app.workers.celery_app import celery_app


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Tarefa mínima para verificar que o worker está consumindo a fila."""
    return "pong"


@celery_app.task(name="resumes.extract")  # type: ignore[untyped-decorator]
def extract_resume(resume_id: str) -> str:
    try:
        provider = get_llm_provider()
    except NotConfiguredError:
        provider = None
    with get_sessionmaker()() as db:
        resume = process_resume(db, uuid.UUID(resume_id), provider=provider, store=get_file_store())
        db.commit()
        return resume.status


@celery_app.task(name="jobs.extract")  # type: ignore[untyped-decorator]
def extract_job(job_id: str) -> str:
    try:
        provider = get_llm_provider()
    except NotConfiguredError:
        provider = None
    with get_sessionmaker()() as db:
        job = process_job(db, uuid.UUID(job_id), provider=provider)
        db.commit()
        return job.extraction_status


@celery_app.task(name="discovery.collect_boards")  # type: ignore[untyped-decorator]
def collect_boards() -> dict[str, int]:
    """Consulta os quadros vencidos do catálogo e cruza as vagas novas com as buscas salvas."""
    collected = new_jobs = discovered = 0
    with get_sessionmaker()() as db:
        catalog.seed_catalog(db)
        db.commit()
        client = get_ats_client()
        for board in catalog.due_boards(db, datetime.now(UTC)):
            ids = catalog.collect_board(db, board, client)
            discovered += prefilter.match_jobs(db, ids)
            db.commit()  # um quadro por vez: falha em um não perde os outros
            collected += 1
            new_jobs += len(ids)
    return {"boards": collected, "new_jobs": new_jobs, "discovered": discovered}


@celery_app.task(name="discovery.expire")  # type: ignore[untyped-decorator]
def expire_discoveries() -> int:
    with get_sessionmaker()() as db:
        count = expire_old(db)
        db.commit()
        return count
