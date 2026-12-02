"""Garante que o bucket de armazenamento exista (usado no ambiente local pelo Docker Compose).

Uso: `python -m app.core.storage_setup`. Tenta por até ~60 s enquanto o storage sobe.
"""

import time
from typing import Any

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger

log = get_logger(__name__)


def make_client(settings: Settings) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id.get_secret_value() or None,
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value() or None,
        config=BotoConfig(retries={"max_attempts": 1}),
    )


def ensure_bucket(client: Any, bucket: str) -> bool:
    """Cria o bucket se não existir. Retorna True se criou, False se já existia."""
    try:
        client.head_bucket(Bucket=bucket)
        return False
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code not in {"404", "NoSuchBucket", "NotFound"}:
            raise
    client.create_bucket(Bucket=bucket)
    return True


def ensure_bucket_with_retry(
    client: Any, bucket: str, attempts: int = 30, delay_s: float = 2.0
) -> bool:
    for attempt in range(1, attempts + 1):
        try:
            return ensure_bucket(client, bucket)
        except ClientError:
            raise
        except Exception as exc:  # storage ainda subindo (conexão recusada etc.)
            if attempt == attempts:
                raise
            log.info("storage_not_ready", attempt=attempt, error=type(exc).__name__)
            time.sleep(delay_s)
    return False


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    created = ensure_bucket_with_retry(make_client(settings), settings.s3_bucket)
    log.info("bucket_ready", bucket=settings.s3_bucket, created=created)


if __name__ == "__main__":
    main()
