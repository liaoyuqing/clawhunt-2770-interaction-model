"""Behaviour of the company timeline query, the query AC 3 explains."""

from __future__ import annotations

import datetime as dt
import uuid

import sqlalchemy as sa
from sqlalchemy.orm import Session

from crm.repositories.interaction_repo import (
    RECENT_LIMIT,
    count_by_company,
    list_recent_by_company,
)

BASE = dt.datetime(2026, 1, 1, 8, 0, tzinfo=dt.timezone.utc)


def _seed(
    session: Session,
    tenant: dict[str, uuid.UUID],
    company_id: uuid.UUID,
    count: int,
    *,
    prefix: str,
) -> list[tuple[dt.datetime, str]]:
    rows: list[tuple[dt.datetime, str]] = []
    for index in range(count):
        occurred_at = BASE + dt.timedelta(hours=index)
        session.execute(
            sa.text(
                "insert into crm_interaction "
                "(org_id, company_id, contact_id, type, occurred_at, "
                " duration_minutes, summary) "
                "values (:org_id, :company_id, :contact_id, :type, "
                " :occurred_at, :duration_minutes, :summary)"
            ),
            {
                "org_id": tenant["org_id"],
                "company_id": company_id,
                "contact_id": tenant["contact_id"],
                "type": "meeting",
                "occurred_at": occurred_at,
                "duration_minutes": 30,
                "summary": "{0} interaction {1:03d}".format(prefix, index),
            },
        )
        rows.append((occurred_at, "{0} interaction {1:03d}".format(prefix, index)))
    return rows


def test_list_recent_returns_the_newest_rows_of_one_company(
    conn: sa.Connection, tenant: dict[str, uuid.UUID]
) -> None:
    session = Session(bind=conn)
    seeded = _seed(session, tenant, tenant["company_id"], 25, prefix="member")
    other_company = uuid.uuid4()
    conn.execute(
        sa.text(
            "insert into crm_company (id, org_id, site_id, name) "
            "values (:id, :org_id, null, :name)"
        ),
        {
            "id": other_company,
            "org_id": tenant["org_id"],
            "name": "Sample Member Company 002",
        },
    )
    _seed(session, tenant, other_company, 5, prefix="neighbour")

    rows = list_recent_by_company(
        session,
        org_id=tenant["org_id"],
        company_id=tenant["company_id"],
    )
    assert RECENT_LIMIT == 20
    assert len(rows) == 20
    assert {row.company_id for row in rows} == {tenant["company_id"]}
    stamps = [row.occurred_at for row in rows]
    assert stamps == sorted(stamps, reverse=True)
    newest_twenty = {summary for _, summary in sorted(seeded, reverse=True)[:20]}
    assert {row.summary for row in rows} == newest_twenty
    assert count_by_company(
        session,
        org_id=tenant["org_id"],
        company_id=tenant["company_id"],
    ) == 25


def test_list_recent_skips_soft_deleted_rows(
    conn: sa.Connection, tenant: dict[str, uuid.UUID]
) -> None:
    session = Session(bind=conn)
    _seed(session, tenant, tenant["company_id"], 3, prefix="member")
    conn.execute(
        sa.text(
            "update crm_interaction set deleted_at = now() "
            "where org_id = :org_id and summary = :summary"
        ),
        {"org_id": tenant["org_id"], "summary": "member interaction 002"},
    )
    rows = list_recent_by_company(
        session,
        org_id=tenant["org_id"],
        company_id=tenant["company_id"],
    )
    assert [row.summary for row in rows] == [
        "member interaction 001",
        "member interaction 000",
    ]
    assert count_by_company(
        session,
        org_id=tenant["org_id"],
        company_id=tenant["company_id"],
    ) == 2


def test_other_tenant_sees_nothing(
    conn: sa.Connection, tenant: dict[str, uuid.UUID]
) -> None:
    session = Session(bind=conn)
    _seed(session, tenant, tenant["company_id"], 2, prefix="member")
    rows = list_recent_by_company(
        session,
        org_id=uuid.uuid4(),
        company_id=tenant["company_id"],
    )
    assert rows == []