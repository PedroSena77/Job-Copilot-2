"""Checagens de dependências usadas pelo GET /health."""

import time
from collections.abc import Callable
from dataclasses import dataclass

import boto3
import redis
from botocore.config import Config as BotoConfig
from sqlalchemy import create_engine, text

from app.core.config import Settings


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    latency_ms: int
    error: str | None = None


Check = Callable[[Settings], None]


def check_database(settings: Settings) -> None:
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": int(settings.health_check_timeout_s)},
    )
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    finally:
        engine.dispose()


def check_redis(settings: Settings) -> None:
    client = redis.Redis.from_url(
        settings.redis_url,
        socket_timeout=settings.health_check_timeout_s,
        socket_connect_timeout=settings.health_check_timeout_s,
    )
    try:
        client.ping()
    finally:
        client.close()


def check_storage(settings: Settings) -> None:
    client = boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id.get_secret_value() or None,
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value() or None,
        config=BotoConfig(
            connect_timeout=settings.health_check_timeout_s,
            read_timeout=settings.health_check_timeout_s,
            retries={"max_attempts": 1},
        ),
    )
    client.head_bucket(Bucket=settings.s3_bucket)


DEFAULT_CHECKS: dict[str, Check] = {
    "database": check_database,
    "redis": check_redis,
    "storage": check_storage,
}


def run_checks(settings: Settings, checks: dict[str, Check]) -> dict[str, CheckResult]:
    results: dict[str, CheckResult] = {}
    for name, check in checks.items():
        start = time.perf_counter()
        try:
            check(settings)
            results[name] = CheckResult(ok=True, latency_ms=_elapsed_ms(start))
        except Exception as exc:  # qualquer falha vira "não saudável"
            # Só o tipo do erro: mensagens de driver podem conter host, usuário ou senha.
            results[name] = CheckResult(
                ok=False, latency_ms=_elapsed_ms(start), error=type(exc).__name__
            )
    return results


def _elapsed_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)
