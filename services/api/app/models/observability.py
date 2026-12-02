import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import Integer, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import JSONB, Base, Created, enum_check, fk
from app.models.enums import AIPurpose, AIRunStatus


class AIRun(Created, Base):
    """Registro de toda chamada de IA (CLAUDE.md). Nunca guarda a entrada em claro."""

    __tablename__ = "ai_runs"
    __table_args__ = (
        enum_check("purpose", AIPurpose),
        enum_check("status", AIRunStatus),
    )

    user_id: Mapped[uuid.UUID] = fk("users.id")
    trace_id: Mapped[str | None] = mapped_column(String(64), index=True)
    purpose: Mapped[str] = mapped_column(String(30))
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(100))
    prompt_name: Mapped[str] = mapped_column(String(60))
    prompt_version: Mapped[str] = mapped_column(String(20))
    # hash da entrada já mascarada
    input_hash: Mapped[str] = mapped_column(String(64))
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    cost_estimate_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))
    error_code: Mapped[str | None] = mapped_column(String(100))
    attempt: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
