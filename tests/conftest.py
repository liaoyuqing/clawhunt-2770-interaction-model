"""Shared pytest fixtures.

Every test runs against a real PostgreSQL 16 instance (the database the
connection URL in ``CRM_DATABASE_URL`` points at). The whole suite works
inside one throw-away schema that is created before the session and dropped
afterwards, so nothing outside that schema is touched.
"""

from __future__ import annotations

import os
import pathlib
import uuid
from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

ROOT = pathlib.Path(__file__).resolve().parents[1]
URL_ENV = "CRM_DATABASE_URL"
URL_EXAMPLE = "postgresql+psycopg://<user>:<password>@<host>:<port>/<database>"
TEST_SCHEMA = "p2770_pytest"


def database_url() -> str:
    url = os.environ.get(URL_ENV, "").strip()
    if not url:
        pytest.exit(
            f"{URL_ENV} is not set; export it first, for example {URL_EXAMPLE}",
            returncode=2,
        )
    return url


def make_engine(schema: str | None = None) -> sa.Engine:
    kwargs: dict[str, object] = {}
    if schema:
        kwargs["connect_args"] = {"options": f"-csearch_path={schema},public"}
    return sa.create_engine(database_url(), pool_pre_ping=True, **kwargs)


def alembic_config(schema: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    # configparser treats % as interpolation; the URL may carry %23 style escapes.
    cfg.set_main_option("sqlalchemy.url", database_url().replace("%", "%%"))
    os.environ["CRM_DB_SCHEMA"] = schema
    return cfg


def create_schema(name: str) -> None:
    engine = make_engine()
    with engine.begin() as conn:
        conn.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{name}" CASCADE')
        conn.exec_driver_sql(f'CREATE SCHEMA "{name}"')
    engine.dispose()


def drop_schema(name: str) -> None:
    engine = make_engine()
    with engine.begin() as conn:
        conn.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{name}" CASCADE')
    engine.dispose()


def list_tables(engine: sa.Engine, schema: str) -> set[str]:
    with engine.connect() as conn:
        rows = conn.exec_driver_sql(
            "select table_name from information_schema.tables "
            "where table_schema = %(schema)s",
            {"schema": schema},
        ).fetchall()
    return {row[0] for row in rows}


@pytest.fixture(scope="session")
def migrated_schema() -> Iterator[str]:
    create_schema(TEST_SCHEMA)
    cfg = alembic_config(TEST_SCHEMA)
    command.upgrade(cfg, 'head')
    try:
        yield TEST_SCHEMA
    finally:
        drop_schema(TEST_SCHEMA)
        os.environ.pop("CRM_DB_SCHEMA", None)


@pytest.fixture(scope="session")
def engine(migrated_schema: str) -> Iterator[sa.Engine]:
    eng = make_engine(migrated_schema)
    yield eng
    eng.dispose()


@pytest.fixture()
def conn(engine: sa.Engine) -> Iterator[sa.Connection]:
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()


@pytest.fixture()
def tenant(conn: sa.Connection) -> dict[str, uuid.UUID]:
    """One fictional org with one member company and one contact."""
    org_id = uuid.uuid4()
    company_id = uuid.uuid4()
    contact_id = uuid.uuid4()
    conn.execute(
        sa.text(
            "insert into crm_company (id, org_id, site_id, name) "
            "values (:id, :org_id, null, :name)"
        ),
        {"id": company_id, "org_id": org_id, "name": "Sample Member Company 001"},
    )
    conn.execute(
        sa.text(
            "insert into crm_contact (id, org_id, company_id, name) "
            "values (:id, :org_id, :company_id, :name)"
        ),
        {
            "id": contact_id,
            "org_id": org_id,
            "company_id": company_id,
            "name": "Sample Contact 001",
        },
    )
    return {"org_id": org_id, "company_id": company_id, "contact_id": contact_id}