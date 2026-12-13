"""Engine and session helpers.

No connection string, host or credential is stored in the repository: the
URL is taken from CRM_DATABASE_URL and the optional schema from
CRM_DB_SCHEMA (used by the test harness to isolate each run).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa
from sqlalchemy.orm import Session, sessionmaker

DATABASE_URL_ENV = "CRM_DATABASE_URL"
SCHEMA_ENV = "CRM_DB_SCHEMA"


def database_url() -> str:
    """Return the configured SQLAlchemy URL or raise a clear error."""
    url = os.environ.get(DATABASE_URL_ENV, "").strip()
    if not url:
        raise RuntimeError(
            DATABASE_URL_ENV + " is required, for example "
            "postgresql+psycopg://<user>:<password>@<host>:<port>/<database>"
        )
    return url


def connect_args() -> dict[str, str]:
    """Pin the session search_path when CRM_DB_SCHEMA is set."""
    schema = os.environ.get(SCHEMA_ENV, "").strip()
    if not schema:
        return {}
    return {"options": "-csearch_path=" + schema + ",public"}


def create_db_engine(url: str | None = None) -> sa.Engine:
    return sa.create_engine(
        url or database_url(),
        pool_pre_ping=True,
        connect_args=connect_args(),
    )


@contextmanager
def session_scope(engine: sa.Engine | None = None) -> Iterator[Session]:
    """Transactional scope: commit on success, roll back on error."""
    own_engine = engine is None
    engine = engine or create_db_engine()
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        if own_engine:
            engine.dispose()
