"""Sessões de login e tokens de uso único (confirmação de e-mail, redefinição de senha)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Created, enum_check, fk
from app.models.enums import EmailTokenPurpose


class AuthSession(Created, Base):
    """Uma sessão por dispositivo. O refresh token é guardado só como hash e trocado a cada uso."""

    __tablename__ = "auth_sessions"

    user_id: Mapped[uuid.UUID] = fk("users.id")
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmailToken(Created, Base):
    __tablename__ = "email_tokens"
    __table_args__ = (enum_check("purpose", EmailTokenPurpose),)

    user_id: Mapped[uuid.UUID] = fk("users.id")
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
