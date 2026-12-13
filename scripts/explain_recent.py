"""Explain the company timeline query and prove it walks the dedicated index.

The SQL below is the statement SQLAlchemy renders for
crm.repositories.interaction_repo.list_recent_by_company: tenant scope plus
company equality, newest first, twenty rows, soft-deleted rows excluded.

Usage:
    python scripts/explain_recent.py

Exit code 0 means the plan contains the expected index name; the printed plan
is the raw PostgreSQL output and is reproduced verbatim in the README.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

import sqlalchemy as sa

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from crm.db import create_db_engine  # noqa: E402

INDEX_NAME = "ix_crm_interaction_org_company_occurred_at"

QUERY = (
    "SELECT id, org_id, company_id, contact_id, type, occurred_at, "
    "duration_minutes, summary, next_action, next_action_due, source, "
    "owner_user_id, created_at, updated_at "
    "FROM crm_interaction "
    "WHERE org_id = '{org_id}'::uuid "
    "AND company_id = '{company_id}'::uuid "
    "AND deleted_at IS NULL "
    "ORDER BY occurred_at DESC "
    "LIMIT 20"
)


def busiest_company(conn: sa.Connection) -> tuple[str, str, int]:
    row = conn.execute(
        sa.text(
            "select org_id, company_id, count(*) as rows "
            "from crm_interaction group by org_id, company_id "
            "order by rows desc limit 1"
        )
    ).one()
    return str(row.org_id), str(row.company_id), int(row.rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org-id")
    parser.add_argument("--company-id")
    args = parser.parse_args()

    engine = create_db_engine()
    with engine.connect() as conn:
        total = conn.execute(sa.text("select count(*) from crm_interaction")).scalar_one()
        if args.org_id and args.company_id:
            org_id, company_id = args.org_id, args.company_id
            hot = conn.execute(
                sa.text(
                    "select count(*) from crm_interaction "
                    "where org_id = :org_id and company_id = :company_id"
                ),
                {"org_id": org_id, "company_id": company_id},
            ).scalar_one()
        else:
            org_id, company_id, hot = busiest_company(conn)

        sql = QUERY.format(org_id=org_id, company_id=company_id)
        print("total interactions:", total)
        print("rows for the explained company:", hot)
        print("index under test:", INDEX_NAME)
        print()
        print("SQL:")
        print(sql)
        print()
        plan = conn.execute(
            sa.text("EXPLAIN (ANALYZE, BUFFERS) " + sql)
        ).scalars().all()
        print("PLAN:")
        for line in plan:
            print(line)
        print()
        returned = conn.execute(sa.text(sql)).all()
        print("returned rows:", len(returned))
    engine.dispose()

    text_plan = "\n".join(plan)
    if INDEX_NAME not in text_plan:
        print("RESULT: FAIL - the plan does not use", INDEX_NAME)
        return 1
    if len(returned) != 20:
        print("RESULT: FAIL - expected 20 rows, got", len(returned))
        return 1
    print("RESULT: OK - plan uses", INDEX_NAME)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())