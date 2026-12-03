"""Celery: worker (tarefas assíncronas) e beat (agendamentos).

Agendamentos (UTC): coleta do catálogo de vagas a cada hora (cada quadro é consultado no
máximo uma vez por dia; os parados, uma vez por semana) e limpeza das descobertas antigas.
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "job_copilot",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=300,
    beat_schedule={
        "discovery-collect-boards": {
            "task": "discovery.collect_boards",
            "schedule": crontab(minute=17),
        },
        "discovery-expire": {
            "task": "discovery.expire",
            "schedule": crontab(hour=6, minute=41),
        },
    },
)
