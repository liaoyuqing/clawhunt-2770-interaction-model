"""Structural contract of the migrated crm_interaction table (AC 1 artefacts).

These assertions read the live PostgreSQL catalog, so they fail if a hand edit
of the migration file silently changes a type, a default, an index order or a
constraint expression.
"""

from __future__ import annotations

import sqlalchemy as sa

TABLE = "crm_interaction"

EXPECTED_COLUMNS = {
    "id": ("uuid", "NO", "gen_random_uuid()", None),
    "org_id": ("uuid", "NO", None, None),
    "site_id": ("uuid", "YES", None, None),
    "company_id": ("uuid", "NO", None, None),
    "contact_id": ("uuid", "YES", None, None),
    "type": ("character varying", "NO", None, 20),
    "occurred_at": ("timestamp with time zone", "NO", None, None),
    "duration_minutes": ("integer", "YES", None, None),
    "summary": ("text", "NO", None, None),
    "next_action": ("character varying", "YES", None, 200),
    "next_action_due": ("date", "YES", None, None),
    "lead_id": ("uuid", "YES", None, None),
    "opportunity_id": ("uuid", "YES", None, None),
    "source": ("character varying", "NO", "'manual'::character varying", 20),
    "owner_user_id": ("uuid", "YES", None, None),
    "merged_into_id": ("uuid", "YES", None, None),
    "created_at": ("timestamp with time zone", "NO", "now()", None),
    "created_by": ("uuid", "YES", None, None),
    "updated_at": ("timestamp with time zone", "NO", "now()", None),
    "deleted_at": ("timestamp with time zone", "YES", None, None),
}

EXPECTED_INDEXES = {
    "ix_crm_interaction_org_company_occurred_at": (
        "btree",
        "(org_id, company_id, occurred_at DESC)",
    ),
    "ix_crm_interaction_org_contact_occurred_at": (
        "btree",
        "(org_id, contact_id, occurred_at DESC)",
    ),
    "ix_crm_interaction_org_owner_occurred_at": (
        "btree",
        "(org_id, owner_user_id, occurred_at DESC)",
    ),
    "ix_crm_interaction_summary_trgm": ("gin", "(summary gin_trgm_ops)"),
}


def _constraint_defs(conn: sa.Connection, schema: str) -> dict[str, str]:
    rows = conn.execute(
        sa.text(
            "select con.conname, pg_get_constraintdef(con.oid) as ddl "
            "from pg_constraint con "
            "join pg_class rel on rel.oid = con.conrelid "
            "join pg_namespace ns on ns.oid = rel.relnamespace "
            "where rel.relname = :table and ns.nspname = :schema "
            "order by con.conname"
        ),
        {"table": TABLE, "schema": schema},
    ).all()
    return {row.conname: row.ddl for row in rows}


def test_column_types_nullability_and_defaults(
    conn: sa.Connection, migrated_schema: str
) -> None:
    rows = conn.execute(
        sa.text(
            "select column_name, data_type, is_nullable, "
            "coalesce(column_default, '') as column_default, "
            "character_maximum_length "
            "from information_schema.columns "
            "where table_schema = :schema and table_name = :table"
        ),
        {"schema": migrated_schema, "table": TABLE},
    ).all()
    actual = {
        row.column_name: (
            row.data_type,
            row.is_nullable,
            row.column_default or None,
            row.character_maximum_length,
        )
        for row in rows
    }
    assert set(actual) == set(EXPECTED_COLUMNS)
    for name, expected in EXPECTED_COLUMNS.items():
        assert actual[name] == expected, (name, actual[name], expected)


def test_check_constraints_are_installed(
    conn: sa.Connection, migrated_schema: str
) -> None:
    defs = _constraint_defs(conn, migrated_schema)
    duration = defs["ck_crm_interaction_duration_minutes"]
    assert "duration_minutes" in duration
    assert "<= 1440" in duration and ">= 0" in duration
    summary = defs["ck_crm_interaction_summary_length"]
    assert "char_length(summary)" in summary
    assert "<= 5000" in summary and ">= 1" in summary
    assert "visit" in defs["ck_crm_interaction_type"]
    assert "manual" in defs["ck_crm_interaction_source"]


def test_foreign_keys_and_delete_actions(
    conn: sa.Connection, migrated_schema: str
) -> None:
    defs = _constraint_defs(conn, migrated_schema)
    expected = {
        "fk_crm_interaction_company_id": [
            "REFERENCES crm_company(id)",
            "ON DELETE RESTRICT",
        ],
        "fk_crm_interaction_contact_id": [
            "REFERENCES crm_contact(id)",
            "ON DELETE SET NULL",
        ],
        "fk_crm_interaction_merged_into_id": [
            "REFERENCES crm_interaction(id)",
            "ON DELETE SET NULL",
        ],
    }
    for name, fragments in expected.items():
        definition = defs[name]
        for fragment in fragments:
            assert fragment in definition, (name, definition)


def test_indexes_match_the_query_shapes(
    conn: sa.Connection, migrated_schema: str
) -> None:
    rows = conn.execute(
        sa.text(
            "select indexname, indexdef from pg_indexes "
            "where schemaname = :schema and tablename = :table"
        ),
        {"schema": migrated_schema, "table": TABLE},
    ).all()
    defs = {row.indexname: row.indexdef for row in rows}
    for name, (method, columns) in EXPECTED_INDEXES.items():
        assert name in defs, sorted(defs)
        definition = defs[name]
        assert f"USING {method} " in definition, definition
        assert columns in definition, definition
    trgm = defs["ix_crm_interaction_summary_trgm"]
    assert "gin_trgm_ops" in trgm, trgm


def test_primary_key_is_the_uuid_id(conn: sa.Connection, migrated_schema: str) -> None:
    defs = _constraint_defs(conn, migrated_schema)
    assert defs["pk_crm_interaction"] == "PRIMARY KEY (id)"


def test_trgm_extension_is_available(conn: sa.Connection) -> None:
    installed = conn.execute(
        sa.text("select extversion from pg_extension where extname = 'pg_trgm'")
    ).scalar_one_or_none()
    assert installed is not None