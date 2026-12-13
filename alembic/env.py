"""Alembic environment.

Connection settings are read from the environment only:

* CRM_DATABASE_URL - SQLAlchemy URL of the target database (required)
* CRM_DB_SCHEMA   - optional schema; when set the session search_path is
                    pinned to "<schema>,public" so a test run never touches
                    the default schema.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

import sqlalchemy as sa
from alembic import context

from crm.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _database_url() -> str:
    url = os.environ.get("CRM_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("CRM_DATABASE_URL is required to run migrations")
    return url


def _schema() -> str | None:
    schema = os.environ.get("CRM_DB_SCHEMA", "").strip()
    return schema or None


def _connect_args() -> dict[str, str]:
    schema = _schema()
    if schema is None:
        return {}
    return {"options": "-csearch_path=" + schema + ",public"}


def _include_object(object_, name, type_, reflected, compare_to) -> bool:
    """Keep Alembic\'s own revision table out of autogenerate comparisons."""
    if type_ == "table" and name == "alembic_version":
        return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        compare_server_default=True,
        include_object=_include_object,
        dialect_opts={"paramstyle": "named"},
        version_table_schema=_schema(),
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = sa.create_engine(
        _database_url(),
        pool_pre_ping=True,
        connect_args=_connect_args(),
    )
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            include_object=_include_object,
            version_table_schema=_schema(),
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()