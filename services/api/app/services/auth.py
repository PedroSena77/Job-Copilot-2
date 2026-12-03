"""Regras de autenticação. Os endpoints (app/api/v1/auth.py) só traduzem HTTP ↔ estas funções."""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.email import EmailSender, OutgoingEmail, send_safely
from app.core.logging import get_logger
from app.core.rate_limit import RateLimiter
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_csrf_token,
    new_opaque_token,
    password_needs_rehash,
    verify_password,
)
from app.models import AuthSession, EmailToken, User
from app.models.enums import EmailTokenPurpose

log = get_logger(__name__)


class TooManyAttemptsError(Exception):
    pass


@dataclass(frozen=True)
class SessionTokens:
    access: str
    refresh: str
    csrf: str


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _now() -> datetime:
    return datetime.now(UTC)


def _find_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == normalize_email(email)))


def _issue_email_token(db: Session, user: User, purpose: EmailTokenPurpose, ttl: timedelta) -> str:
    # Um pedido novo invalida os anteriores de mesma finalidade.
    db.execute(
        update(EmailToken)
        .where(
            EmailToken.user_id == user.id,
            EmailToken.purpose == purpose.value,
            EmailToken.used_at.is_(None),
        )
        .values(used_at=_now())
    )
    token = new_opaque_token()
    db.add(
        EmailToken(
            user_id=user.id,
            purpose=purpose.value,
            token_hash=hash_token(token),
            expires_at=_now() + ttl,
        )
    )
    db.flush()
    return token


def _consume_email_token(db: Session, token: str, purpose: EmailTokenPurpose) -> User | None:
    row = db.scalar(
        select(EmailToken).where(
            EmailToken.token_hash == hash_token(token),
            EmailToken.purpose == purpose.value,
        )
    )
    if row is None or row.used_at is not None or row.expires_at <= _now():
        return None
    row.used_at = _now()
    return db.get(User, row.user_id)


# --- Cadastro e confirmação de e-mail ---


def register(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str | None,
    sender: EmailSender,
    settings: Settings,
) -> None:
    """Sempre responde igual para quem chama: não revela se o e-mail já tem conta."""
    email = normalize_email(email)
    existing = _find_user_by_email(db, email)
    if existing is not None:
        send_safely(
            sender,
            OutgoingEmail(
                to=email,
                subject="Você já tem uma conta no Job Copilot",
                text=(
                    "Alguém (talvez você) tentou criar uma conta com este e-mail, "
                    "mas ela já existe.\n\n"
                    f"Para entrar: {settings.app_url}/login\n"
                    f"Esqueceu a senha? {settings.app_url}/esqueci-senha\n\n"
                    "Se não foi você, pode ignorar esta mensagem."
                ),
            ),
        )
        return

    user = User(email=email, password_hash=hash_password(password), full_name=full_name)
    db.add(user)
    db.flush()
    log.info("user_registered", user_id=str(user.id))
    send_verification(db, user, sender=sender, settings=settings)


def send_verification(db: Session, user: User, *, sender: EmailSender, settings: Settings) -> None:
    if user.email_verified_at is not None:
        return
    token = _issue_email_token(
        db, user, EmailTokenPurpose.VERIFY_EMAIL, timedelta(hours=settings.email_token_hours)
    )
    send_safely(
        sender,
        OutgoingEmail(
            to=user.email,
            subject="Confirme seu e-mail no Job Copilot",
            text=(
                "Para confirmar seu e-mail, abra o link abaixo:\n\n"
                f"{settings.app_url}/verificar-email?token={token}\n\n"
                f"O link vale por {settings.email_token_hours} horas."
            ),
        ),
    )


def verify_email(db: Session, token: str) -> bool:
    user = _consume_email_token(db, token, EmailTokenPurpose.VERIFY_EMAIL)
    if user is None:
        return False
    if user.email_verified_at is None:
        user.email_verified_at = _now()
    log.info("email_verified", user_id=str(user.id))
    return True


# --- Login, sessão e logout ---


def _attempt_keys(email: str, ip: str | None) -> list[str]:
    email_key = hashlib.sha256(normalize_email(email).encode()).hexdigest()[:32]
    keys = [f"login:email:{email_key}"]
    if ip:
        keys.append(f"login:ip:{ip}")
    return keys


def authenticate(
    db: Session,
    *,
    email: str,
    password: str,
    ip: str | None,
    limiter: RateLimiter,
    settings: Settings,
) -> User | None:
    keys = _attempt_keys(email, ip)
    # Limite por IP é mais folgado (várias pessoas podem compartilhar o mesmo IP).
    limits = [settings.login_max_attempts, settings.login_max_attempts * 4]
    if any(limiter.count(k) >= lim for k, lim in zip(keys, limits, strict=False)):
        raise TooManyAttemptsError

    user = _find_user_by_email(db, email)
    if not verify_password(password, user.password_hash if user else None) or user is None:
        window = settings.login_window_minutes * 60
        for key in keys:
            limiter.hit(key, window)
        log.info("login_failed")
        return None

    limiter.reset(keys[0])
    if user.password_hash and password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    log.info("login_succeeded", user_id=str(user.id))
    return user


def start_session(db: Session, user: User, settings: Settings) -> SessionTokens:
    refresh = new_opaque_token()
    db.add(
        AuthSession(
            user_id=user.id,
            refresh_token_hash=hash_token(refresh),
            expires_at=_now() + timedelta(days=settings.refresh_token_days),
        )
    )
    db.flush()
    return SessionTokens(
        access=create_access_token(user.id, settings), refresh=refresh, csrf=new_csrf_token()
    )


def _find_session(db: Session, refresh: str) -> AuthSession | None:
    return db.scalar(
        select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(refresh))
    )


def revoke_all_sessions(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def rotate_session(db: Session, refresh: str, settings: Settings) -> SessionTokens | None:
    """Troca o refresh token.

    Reuso de um token já trocado indica roubo: derruba todas as sessões do usuário.
    """
    row = _find_session(db, refresh)
    if row is None:
        return None
    if row.revoked_at is not None:
        log.warning("refresh_token_reuse", user_id=str(row.user_id))
        revoke_all_sessions(db, row.user_id)
        return None
    if row.expires_at <= _now():
        return None
    user = db.get(User, row.user_id)
    if user is None:
        return None
    row.revoked_at = _now()
    row.last_used_at = _now()
    return start_session(db, user, settings)


def end_session(db: Session, refresh: str | None) -> None:
    if not refresh:
        return
    row = _find_session(db, refresh)
    if row is not None and row.revoked_at is None:
        row.revoked_at = _now()


# --- Recuperação de senha ---


def request_password_reset(
    db: Session, email: str, *, sender: EmailSender, settings: Settings
) -> None:
    user = _find_user_by_email(db, email)
    if user is None:
        return  # mesma resposta para quem chama; nada é enviado
    token = _issue_email_token(
        db,
        user,
        EmailTokenPurpose.RESET_PASSWORD,
        timedelta(minutes=settings.password_reset_minutes),
    )
    send_safely(
        sender,
        OutgoingEmail(
            to=user.email,
            subject="Redefinição de senha do Job Copilot",
            text=(
                "Recebemos um pedido para redefinir sua senha. Para criar uma nova, abra:\n\n"
                f"{settings.app_url}/redefinir-senha?token={token}\n\n"
                f"O link vale por {settings.password_reset_minutes} minutos. "
                "Se não foi você, ignore esta mensagem: sua senha continua a mesma."
            ),
        ),
    )


def reset_password(db: Session, token: str, new_password: str) -> bool:
    user = _consume_email_token(db, token, EmailTokenPurpose.RESET_PASSWORD)
    if user is None:
        return False
    user.password_hash = hash_password(new_password)
    # Quem redefine a senha pelo link do e-mail comprovou acesso ao e-mail.
    if user.email_verified_at is None:
        user.email_verified_at = _now()
    revoke_all_sessions(db, user.id)
    log.info("password_reset", user_id=str(user.id))
    return True
