"""The audit table rejects updates and deletes, and the migration matches the ORM."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, OperationalError, StatementError

from quay.db import make_engine
from quay.models import AuditEvent, Base
from quay.services.audit import audit


def test_migration_matches_the_orm(database_url) -> None:
    engine = make_engine(database_url)
    tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert tables == set(Base.metadata.tables)
    for name, table in Base.metadata.tables.items():
        columns = {column["name"] for column in inspect(engine).get_columns(name)}
        assert columns == {column.name for column in table.columns}
    engine.dispose()


def test_audit_log_rejects_updates_and_deletes(database_url) -> None:
    from quay.config import get_settings
    from quay.db import session_scope

    with session_scope() as session:
        audit(
            session,
            signal_id=None,
            action="seed",
            actor="test",
            payload={"ok": True},
            when=get_settings().clock(),
        )
    engine = make_engine(database_url)
    with engine.begin() as connection:
        with pytest.raises((IntegrityError, OperationalError, StatementError)):
            connection.execute(text("UPDATE audit_events SET action = 'tamper'"))
    with engine.begin() as connection:
        with pytest.raises((IntegrityError, OperationalError, StatementError)):
            connection.execute(text("DELETE FROM audit_events"))
    engine.dispose()

    from quay.db import session_scope as scope

    with scope() as session:
        row = session.query(AuditEvent).one()
        row.action = "tamper"
        with pytest.raises(RuntimeError, match="append-only"):
            session.flush()
        session.rollback()
