"""Consentimentos, exportação e exclusão definitiva de dados (LGPD; docs/ai-rules.md)."""

import hashlib
import hmac
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from itertools import pairwise
from typing import Any

from sqlalchemy import Table, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (metadata completo)
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import verify_password
from app.db.base import Base
from app.models import GLOBAL_TABLES, AccountDeletion, Consent, OAuthAccount, User
from app.models.enums import ConsentPurpose
from app.schemas.identity import ConsentChoice, ConsentItemOut, ConsentStateOut, UserOut

log = get_logger(__name__)

REQUIRED_CONSENTS = frozenset({ConsentPurpose.TERMS})

# Colunas que nunca saem na exportação: segredos e dados internos sem valor para a pessoa.
EXPORT_EXCLUDED_COLUMNS = frozenset(
    {
        "password_hash",
        "refresh_token_hash",
        "token_hash",
        "verification_payload_encrypted",
        "address_token",
        "embedding",
        "input_hash",
    }
)
EXPORT_EXCLUDED_TABLES = frozenset({"auth_sessions", "email_tokens", "alembic_version"})


class ConsentError(Exception):
    pass


# --- Consentimentos ---


def _latest_consents(db: Session, user_id: uuid.UUID) -> dict[str, Consent]:
    rows = db.scalars(
        select(Consent).where(Consent.user_id == user_id).order_by(Consent.created_at)
    ).all()
    latest: dict[str, Consent] = {}
    for row in rows:  # ordem cronológica: o último vence
        latest[row.purpose] = row
    return latest


def has_consent(db: Session, user_id: uuid.UUID, purpose: ConsentPurpose) -> bool:
    row = _latest_consents(db, user_id).get(purpose.value)
    return bool(row and row.granted)


def consent_state(db: Session, user: User, settings: Settings) -> ConsentStateOut:
    latest = _latest_consents(db, user.id)
    terms = latest.get(ConsentPurpose.TERMS.value)
    complete = bool(
        terms and terms.granted and terms.policy_version == settings.privacy_policy_version
    )
    items = [
        ConsentItemOut(
            purpose=p,
            granted=bool(latest.get(p.value) and latest[p.value].granted),
            required=p in REQUIRED_CONSENTS,
            policy_version=latest[p.value].policy_version if p.value in latest else None,
            updated_at=latest[p.value].created_at if p.value in latest else None,
        )
        for p in ConsentPurpose
    ]
    return ConsentStateOut(
        policy_version=settings.privacy_policy_version, onboarding_complete=complete, items=items
    )


def update_consents(
    db: Session, user: User, choices: list[ConsentChoice], settings: Settings
) -> None:
    """Grava uma linha nova só para o que mudou (ou para reaceite de versão nova)."""
    latest = _latest_consents(db, user.id)
    for choice in choices:
        if choice.purpose in REQUIRED_CONSENTS and not choice.granted:
            raise ConsentError(
                "O aceite dos termos é necessário para usar o app. "
                "Para retirá-lo, exclua sua conta em Configurações."
            )
        current = latest.get(choice.purpose.value)
        unchanged = (
            current is not None
            and current.granted == choice.granted
            and current.policy_version == settings.privacy_policy_version
        )
        if unchanged:
            continue
        now = datetime.now(UTC)
        db.add(
            Consent(
                user_id=user.id,
                purpose=choice.purpose.value,
                granted=choice.granted,
                policy_version=settings.privacy_policy_version,
                granted_at=now,
                revoked_at=None if choice.granted else now,
            )
        )
        log.info(
            "consent_changed",
            user_id=str(user.id),
            purpose=choice.purpose.value,
            granted=choice.granted,
        )
    db.flush()


# --- Exportação ---


def _jsonable(value: Any) -> Any:
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value


def _user_scoped_tables() -> list[tuple[Table, list[Table]]]:
    """Para cada tabela pessoal, o caminho de chaves estrangeiras até `users`."""
    result: list[tuple[Table, list[Table]]] = []
    for table in Base.metadata.sorted_tables:
        if table.name in GLOBAL_TABLES | EXPORT_EXCLUDED_TABLES or table.name == "users":
            continue
        path = _path_to_users(table, frozenset())
        if path is not None:
            result.append((table, path))
    return result


def _path_to_users(table: Table, seen: frozenset[str]) -> list[Table] | None:
    if "user_id" in table.c:
        return [table]
    for fk in table.foreign_keys:
        parent = fk.column.table
        if parent.name in seen or fk.parent.nullable:
            continue
        sub = _path_to_users(parent, seen | {table.name})
        if sub is not None:
            return [table, *sub]
    return None


def _rows_for(
    db: Session, table: Table, path: list[Table], user_id: uuid.UUID
) -> list[dict[str, Any]]:
    stmt = select(table)
    for child, parent in pairwise(path):
        fk = next(f for f in child.foreign_keys if f.column.table is parent)
        stmt = stmt.join(parent, fk.parent == fk.column)
    stmt = stmt.where(path[-1].c.user_id == user_id)
    columns = [c for c in table.c if c.key not in EXPORT_EXCLUDED_COLUMNS]
    return [{c.key: _jsonable(row._mapping[c]) for c in columns} for row in db.execute(stmt).all()]


def export_user_data(db: Session, user: User, settings: Settings) -> dict[str, Any]:
    account = {
        c.key: _jsonable(getattr(user, c.key))
        for c in User.__table__.c
        if c.key not in EXPORT_EXCLUDED_COLUMNS
    }
    data: dict[str, Any] = {
        "exported_at": datetime.now(UTC).isoformat(),
        "policy_version": settings.privacy_policy_version,
        "account": account,
    }
    for table, path in _user_scoped_tables():
        data[table.name] = _rows_for(db, table, path, user.id)
    log.info("data_exported", user_id=str(user.id))
    return data


# --- Exclusão definitiva ---


class ReauthError(Exception):
    pass


def check_reauth(user: User, password: str | None, confirm_email: str | None) -> None:
    if user.password_hash:
        if not password or not verify_password(password, user.password_hash):
            raise ReauthError("Senha incorreta.")
    elif (confirm_email or "").strip().lower() != user.email.lower():
        raise ReauthError("Digite o e-mail da conta para confirmar.")


def deletion_hash(user_id: uuid.UUID, settings: Settings) -> str:
    """Identificador irreversível sem o segredo do servidor.

    Prova que a exclusão aconteceu sem guardar quem era a pessoa.
    """
    key = settings.jwt_secret.get_secret_value().encode()
    return hmac.new(key, str(user_id).encode(), hashlib.sha256).hexdigest()


def delete_account(db: Session, user: User, settings: Settings) -> uuid.UUID:
    user_id = user.id
    db.add(AccountDeletion(user_hash=deletion_hash(user_id, settings)))
    db.delete(user)  # cascata no banco apaga todas as tabelas pessoais
    db.flush()
    log.info("account_deleted", user_hash=deletion_hash(user_id, settings)[:16])
    return user_id


def linked_providers(db: Session, user_id: uuid.UUID) -> list[str]:
    return list(
        db.scalars(select(OAuthAccount.provider).where(OAuthAccount.user_id == user_id)).all()
    )


def user_out(db: Session, user: User) -> UserOut:
    return UserOut.model_validate(user).model_copy(
        update={
            "has_password": user.password_hash is not None,
            "linked_providers": linked_providers(db, user.id),
        }
    )
