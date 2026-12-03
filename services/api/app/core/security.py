"""Senhas (argon2), tokens de sessão (JWT) e tokens de uso único (e-mail, redefinição)."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings

_hasher = PasswordHasher()
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"  # noqa: S105 - tipo do JWT, não é segredo

# Hash fixo usado quando o e-mail não existe: o login leva o mesmo tempo
# com ou sem conta, e o tempo de resposta não revela quais e-mails estão cadastrados.
_DUMMY_HASH = _hasher.hash("senha-inexistente-para-tempo-constante")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def create_access_token(user_id: uuid.UUID, settings: Settings) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "type": ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> uuid.UUID | None:
    """Retorna o id do usuário, ou None se o token for inválido, expirado ou de outro tipo."""
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp", "type"]},
        )
        if payload.get("type") != ACCESS_TOKEN_TYPE:
            return None
        return uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, ValueError):
        return None


def new_opaque_token() -> str:
    """Token aleatório para refresh, confirmação de e-mail e redefinição de senha."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Só o hash vai para o banco: um vazamento do banco não entrega tokens utilizáveis."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(24)
