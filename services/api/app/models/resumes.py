import uuid
from datetime import date
from typing import Any

from sqlalchemy import Boolean, Date, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import JSONB, Base, TimestampedPk, enum_check, fk
from app.models.enums import ResumeItemOrigin, ResumeItemType, ResumeStatus


class Resume(TimestampedPk, Base):
    __tablename__ = "resumes"
    __table_args__ = (
        enum_check("status", ResumeStatus),
        # No máximo um CV base por usuário.
        Index(
            "uq_resumes_one_base_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_base"),
        ),
    )

    user_id: Mapped[uuid.UUID] = fk("users.id")
    title: Mapped[str] = mapped_column(String(200))
    file_key: Mapped[str | None] = mapped_column(String(500))
    mime_type: Mapped[str | None] = mapped_column(String(100))
    raw_text: Mapped[str | None] = mapped_column(Text)
    parsed: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default=ResumeStatus.UPLOADED.value)
    is_base: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class ResumeItem(TimestampedPk, Base):
    """Unidade de evidência do CV.

    Só itens com user_verified=true podem ser fonte de texto gerado.
    """

    __tablename__ = "resume_items"
    __table_args__ = (
        enum_check("type", ResumeItemType),
        enum_check("origin", ResumeItemOrigin),
    )

    resume_id: Mapped[uuid.UUID] = fk("resumes.id")
    type: Mapped[str] = mapped_column(String(20))
    origin: Mapped[str] = mapped_column(String(20), default=ResumeItemOrigin.EXTRACTED.value)
    order_index: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    company: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str | None] = mapped_column(String(200))
    institution: Mapped[str | None] = mapped_column(String(200))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    location: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    # [{id, text}] — cada bullet com id estável
    bullets: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    skills: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    measurable_results: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    user_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
