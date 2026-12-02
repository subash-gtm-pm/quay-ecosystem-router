"""Alembic environment. The URL comes from alembic.ini or DATABASE_URL."""

from __future__ import annotations

from sqlalchemy import engine_from_config, pool

import quay.models  # noqa: F401
from alembic import context
from quay.config import get_settings
from quay.db import Base, ensure_sqlite_parent

config = context.config
target_metadata = Base.metadata


def _url() -> str:
    configured = config.get_main_option("sqlalchemy.url")
    if configured and not str(configured).startswith("driver://"):
        return str(configured)
    return get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = _url()
    ensure_sqlite_parent(section["sqlalchemy.url"])
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
