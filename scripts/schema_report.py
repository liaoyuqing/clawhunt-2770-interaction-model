"""Print the deployed schema facts the ticket is graded on.

Reads only PostgreSQL catalogs, so it shows what the migration actually
produced: tables, column count, index definitions, CHECK and FOREIGN KEY
definitions, row counts, table size and the server / pg_trgm versions.

Usage:
    python scripts/schema_report.py
"""

from __future__ import annotations

import pathlib
import sys

import sqlalchemy as sa

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from crm.db import create_db_engine  # noqa: E402


def main() -> int:
    engine = create_db_engine()
    with engine.connect() as conn:
        print("server:", conn.execute(sa.text("show server_version")).scalar_one())
        print("database:", conn.execute(sa.text("select current_database()")).scalar_one())
        print("schema:", conn.execute(sa.text("select current_schema()")).scalar_one())
        trgm = conn.execute(
            sa.text("select extversion from pg_extension where extname = 'pg_trgm'")
        ).scalar_one_or_none()
        print("pg_trgm:", trgm)
        print("search_path:", conn.execute(sa.text("show search_path")).scalar_one())
        print()

        tables = conn.execute(
            sa.text(
                "select table_name from information_schema.tables "
                "where table_schema = current_schema() order by table_name"
            )
        ).scalars().all()
        print("tables:", ", ".join(tables))
        print()

        columns = conn.execute(
            sa.text(
                "select count(*) from information_schema.columns "
                "where table_schema = current_schema() and table_name = 'crm_interaction'"
            )
        ).scalar_one()
        print("crm_interaction columns:", columns)
        print()

        indexes = conn.execute(
            sa.text(
                "select indexname, indexdef from pg_indexes "
                "where schemaname = current_schema() and tablename = 'crm_interaction' "
                "order by indexname"
            )
        ).all()
        print("indexes:")
        for row in indexes:
            print("  " + row.indexdef)
        print()

        constraints = conn.execute(
            sa.text(
                "select con.conname, pg_get_constraintdef(con.oid) as ddl "
                "from pg_constraint con "
                "join pg_class rel on rel.oid = con.conrelid "
                "join pg_namespace ns on ns.oid = rel.relnamespace "
                "where rel.relname = 'crm_interaction' "
                "and ns.nspname = current_schema() order by con.conname"
            )
        ).all()
        print("constraints:")
        for row in constraints:
            print("  " + row.conname + ": " + row.ddl)
        print()

        try:
            rows = conn.execute(
                sa.text("select count(*) from crm_interaction")
            ).scalar_one()
            size = conn.execute(
                sa.text("select pg_size_pretty(pg_total_relation_size('crm_interaction'))")
            ).scalar_one()
            print("crm_interaction rows:", rows)
            print("crm_interaction total size:", size)
        except sa.exc.ProgrammingError:
            print("crm_interaction table is not present")
    engine.dispose()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())