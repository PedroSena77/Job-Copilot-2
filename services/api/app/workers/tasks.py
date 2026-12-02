from app.workers.celery_app import celery_app


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Tarefa mínima para verificar que o worker está consumindo a fila."""
    return "pong"
