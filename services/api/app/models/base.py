"""Peças comuns dos modelos: chave UUID, timestamps, CHECK de enum e coluna de embedding."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

__all__ = [
    "JSONB",
    "Base",
    "Created",
    "TimestampedPk",
    "UUIDPk",
    "embedding_column",
    "enum_check",
    "fk",
]


class UUIDPk:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class Created(UUIDPk):
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class TimestampedPk(Created):
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


def enum_check(column: str, enum: type[StrEnum], *, nullable: bool = False) -> CheckConstraint:
    """CHECK constraint que restringe a coluna aos valores do enum.

    O nome segue a convenção `ck_<tabela>_<column>_values`.
    """
    values = ", ".join(f"'{v.value}'" for v in enum)
    expr = f"{column} IN ({values})"
    if nullable:
        expr = f"{column} IS NULL OR {expr}"
    return CheckConstraint(expr, name=f"{column}_values")


def fk(target: str, *, ondelete: str = "CASCADE", **kw: Any) -> Any:
    return mapped_column(Uuid, ForeignKey(target, ondelete=ondelete), index=True, **kw)


def embedding_column() -> Any:
    """Embedding sem dimensão fixa: a dimensão é definida na fase 8 junto com o modelo
    de embeddings (docs/decisions.md #27). Índice vetorial entra na mesma migração."""
    return mapped_column(Vector(), nullable=True)
