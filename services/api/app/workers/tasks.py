import uuid

from app.ai.provider import NotConfiguredError, get_llm_provider
from app.core.storage import get_file_store
from app.db.session import get_sessionmaker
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
