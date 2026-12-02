"""Regras estruturais do esquema, checadas sem banco."""

from sqlalchemy import Table

import app.models  # noqa: F401
from app.db.base import Base
from app.models import GLOBAL_TABLES


def _reaches_users(table: Table, seen: frozenset[str] = frozenset()) -> bool:
    if table.name == "users":
        return True
    for fk in table.foreign_keys:
        parent = fk.column.table
        if parent.name in seen or fk.parent.nullable:
            continue
        if _reaches_users(parent, seen | {table.name}):
            return True
    # user_id direto (pode ser nulo em coletas globais, ex.: connector_runs)
    return "user_id" in table.c


def test_every_personal_table_belongs_to_a_user() -> None:
    """Toda tabela que não é global precisa chegar em `users` (isolamento e exclusão em cascata)."""
    orphans = [
        name
        for name, table in Base.metadata.tables.items()
        if name not in GLOBAL_TABLES and not _reaches_users(table)
    ]
    assert orphans == []


def test_global_tables_have_no_personal_data_columns() -> None:
    personal = {"user_id", "email", "full_name", "raw_text", "password_hash"}
    for name in GLOBAL_TABLES:
        assert personal.isdisjoint(Base.metadata.tables[name].c.keys()), name


def test_user_foreign_keys_cascade_on_delete() -> None:
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            if fk.column.table.name == "users":
                assert fk.ondelete == "CASCADE", f"{table.name}.{fk.parent.name}"


def test_traceability_links_cannot_silently_disappear() -> None:
    """Apagar um item do CV não pode apagar em silêncio a fonte de uma frase gerada."""
    for name in ("tailored_change_sources", "match_assessment_sources"):
        fk = next(
            f
            for f in Base.metadata.tables[name].foreign_keys
            if f.column.table.name == "resume_items"
        )
        assert fk.ondelete == "NO ACTION"
        # Checada no fim da transação: a exclusão da conta inteira (cascata) funciona.
        assert fk.constraint is not None
        assert fk.constraint.deferrable and fk.constraint.initially == "DEFERRED"
