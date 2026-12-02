"""Testes contra Postgres e Redis reais. Rodam no CI e com `make test-api-integration`."""

import os

import pytest

from app.core.config import Settings
from app.core.health import check_database, check_redis

pytestmark = pytest.mark.integration

requires_services = pytest.mark.skipif(
    not (os.getenv("DATABASE_URL") and os.getenv("REDIS_URL")),
    reason="DATABASE_URL e REDIS_URL não definidos",
)


@requires_services
def test_database_is_reachable_and_has_pgvector() -> None:
    from sqlalchemy import create_engine, text

    settings = Settings()
    check_database(settings)
    engine = create_engine(settings.database_url)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        version = conn.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
    engine.dispose()
    assert version


@requires_services
def test_redis_is_reachable() -> None:
    check_redis(Settings())
