"""Envio de tarefas para a fila. Nos testes, é trocado por uma versão que roda na hora."""

import uuid
from collections.abc import Callable
from functools import lru_cache

Dispatch = Callable[[uuid.UUID], None]


@lru_cache
def get_resume_dispatcher() -> Dispatch:
    def dispatch(resume_id: uuid.UUID) -> None:
        from app.workers.tasks import extract_resume

        extract_resume.delay(str(resume_id))

    return dispatch


@lru_cache
def get_job_dispatcher() -> Dispatch:
    def dispatch(job_id: uuid.UUID) -> None:
        from app.workers.tasks import extract_job

        extract_job.delay(str(job_id))

    return dispatch
