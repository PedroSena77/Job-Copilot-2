"""Operações no armazenamento S3. Arquivos de cada usuário ficam sob `users/{user_id}/`."""

import uuid
from collections.abc import Callable
from functools import lru_cache

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.storage_setup import make_client

log = get_logger(__name__)

StorageCleaner = Callable[[str], int]


def user_prefix(user_id: uuid.UUID) -> str:
    return f"users/{user_id}/"


def delete_prefix(settings: Settings, prefix: str) -> int:
    """Apaga todos os objetos sob o prefixo. Retorna quantos foram apagados."""
    client = make_client(settings)
    deleted = 0
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=settings.s3_bucket, Prefix=prefix):
        keys = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=settings.s3_bucket, Delete={"Objects": keys})
            deleted += len(keys)
    return deleted


@lru_cache
def get_storage_cleaner() -> StorageCleaner:
    settings = get_settings()

    def clean(prefix: str) -> int:
        try:
            return delete_prefix(settings, prefix)
        except Exception as exc:  # o banco já foi apagado; falha aqui é registrada para reprocessar
            log.error("storage_cleanup_failed", error=type(exc).__name__)
            return 0

    return clean
