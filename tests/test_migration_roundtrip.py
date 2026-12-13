"""AC 1: upgrade -> downgrade -> upgrade round trip, then alembic check.

The test owns a second throw-away schema so the round trip cannot disturb the
schema the rest of the suite is using. Every step asserts the concrete set of
tables that must exist, and the final check proves the checked-in migration
matches the ORM metadata with no pending diff.
"""

from __future__ import annotations

import os

from alembic import command

from conftest import alembic_config, create_schema, drop_schema, list_tables, make_engine

ROUNDTRIP_SCHEMA = "p2770_roundtrip"

HEAD_TABLES = {"alembic_version", "crm_company", "crm_contact", "crm_interaction"}


def test_upgrade_downgrade_upgrade_round_trip() -> None:
    create_schema(ROUNDTRIP_SCHEMA)
    cfg = alembic_config(ROUNDTRIP_SCHEMA)
    engine = make_engine(ROUNDTRIP_SCHEMA)
    try:
        command.upgrade(cfg, "head")
        assert list_tables(engine, ROUNDTRIP_SCHEMA) == HEAD_TABLES
        command.check(cfg)

        command.downgrade(cfg, "base")
        assert list_tables(engine, ROUNDTRIP_SCHEMA) == {"alembic_version"}

        command.upgrade(cfg, "head")
        assert list_tables(engine, ROUNDTRIP_SCHEMA) == HEAD_TABLES
        command.check(cfg)
    finally:
        engine.dispose()
        drop_schema(ROUNDTRIP_SCHEMA)
        os.environ.pop("CRM_DB_SCHEMA", None)