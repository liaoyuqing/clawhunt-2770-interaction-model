"""AC 2: the database itself rejects out-of-range interaction rows.

Every case here writes raw SQL (not the ORM) so that what is proven is the
CHECK / FOREIGN KEY behaviour of the migrated schema, not an application
validator that a bulk import could bypass.
"""

from __future__ import annotations

import datetime as dt
import uuid

import pytest
import sqlalchemy as sa

INSERT = sa.text(
    """
    insert into crm_interaction
        (id, org_id, company_id, contact_id, type, occurred_at,
         duration_minutes, summary, source, owner_user_id, merged_into_id)
    values
        (:id, :org_id, :company_id, :contact_id, :type, :occurred_at,
         :duration_minutes, :summary, :source, :owner_user_id, :merged_into_id)
    """
)

OCCURRED_AT = dt.datetime(2026, 3, 2, 10, 0, tzinfo=dt.timezone.utc)
VALID_SUMMARY = 'Sample visit: reviewed the Q2 meeting room booking plan.'


def insert_row(conn: sa.Connection, tenant: dict[str, uuid.UUID], **overrides: object) -> uuid.UUID:
    params: dict[str, object] = {
        "id": overrides.pop("id", uuid.uuid4()),
        "org_id": tenant["org_id"],
        "company_id": tenant["company_id"],
        "contact_id": tenant["contact_id"],
        "type": "visit",
        "occurred_at": OCCURRED_AT,
        "duration_minutes": 45,
        "summary": VALID_SUMMARY,
        "source": "manual",
        "owner_user_id": uuid.uuid4(),
        "merged_into_id": None,
    }
    params.update(overrides)
    conn.execute(INSERT, params)
    return params["id"]  # type: ignore[return-value]


def count_rows(conn: sa.Connection, tenant: dict[str, uuid.UUID]) -> int:
    return conn.execute(
        sa.text("select count(*) from crm_interaction where org_id = :org_id"),
        {"org_id": tenant["org_id"]},
    ).scalar_one()


def assert_rejected(
    conn: sa.Connection,
    tenant: dict[str, uuid.UUID],
    expected_constraint: str,
    **overrides: object,
) -> str:
    """Insert one row, expect the database to refuse it, name the constraint."""
    before = count_rows(conn, tenant)
    with pytest.raises(sa.exc.IntegrityError) as excinfo:
        with conn.begin_nested():
            insert_row(conn, tenant, **overrides)
    message = str(excinfo.value.orig)
    assert expected_constraint in message, message
    assert count_rows(conn, tenant) == before
    return message


def test_valid_row_is_accepted(conn: sa.Connection, tenant: dict[str, uuid.UUID]) -> None:
    insert_row(conn, tenant)
    assert count_rows(conn, tenant) == 1


@pytest.mark.parametrize(
    ("duration_minutes", "constraint"),
    [
        (1441, "ck_crm_interaction_duration_minutes"),
        (-1, "ck_crm_interaction_duration_minutes"),
        (144000, "ck_crm_interaction_duration_minutes"),
    ],
)
def test_duration_out_of_range_is_rejected(
    conn: sa.Connection,
    tenant: dict[str, uuid.UUID],
    duration_minutes: int,
    constraint: str,
) -> None:
    message = assert_rejected(conn, tenant, constraint, duration_minutes=duration_minutes)
    assert "violates check constraint" in message


@pytest.mark.parametrize('duration_minutes', [0, 1440])
def test_duration_boundary_values_are_accepted(
    conn: sa.Connection, tenant: dict[str, uuid.UUID], duration_minutes: int
) -> None:
    insert_row(conn, tenant, duration_minutes=duration_minutes)
    assert count_rows(conn, tenant) == 1


def test_null_duration_is_accepted(conn: sa.Connection, tenant: dict[str, uuid.UUID]) -> None:
    insert_row(conn, tenant, duration_minutes=None)
    assert count_rows(conn, tenant) == 1


@pytest.mark.parametrize(
    ("summary", "constraint"),
    [
        pytest.param("", "ck_crm_interaction_summary_length", id="empty-string"),
        pytest.param("x" * 5001, "ck_crm_interaction_summary_length", id="len-5001"),
        pytest.param("x" * 5005, "ck_crm_interaction_summary_length", id="len-5005"),
    ],
)
def test_summary_out_of_range_is_rejected(
    conn: sa.Connection,
    tenant: dict[str, uuid.UUID],
    summary: str,
    constraint: str,
) -> None:
    message = assert_rejected(conn, tenant, constraint, summary=summary)
    assert "violates check constraint" in message


@pytest.mark.parametrize('size', [1, 5000])
def test_summary_boundary_lengths_are_accepted(
    conn: sa.Connection, tenant: dict[str, uuid.UUID], size: int
) -> None:
    insert_row(conn, tenant, summary="x" * size)
    assert count_rows(conn, tenant) == 1


def test_null_summary_is_rejected(conn: sa.Connection, tenant: dict[str, uuid.UUID]) -> None:
    with pytest.raises(sa.exc.IntegrityError) as excinfo:
        with conn.begin_nested():
            insert_row(conn, tenant, summary=None)
    assert "not-null constraint" in str(excinfo.value.orig)


@pytest.mark.parametrize(
    ("column", "value", "constraint"),
    [
        ("type", "fax", "ck_crm_interaction_type"),
        ("source", "api", "ck_crm_interaction_source"),
    ],
)
def test_unknown_enum_values_are_rejected(
    conn: sa.Connection,
    tenant: dict[str, uuid.UUID],
    column: str,
    value: str,
    constraint: str,
) -> None:
    assert_rejected(conn, tenant, constraint, **{column: value})


def test_source_defaults_to_manual(conn: sa.Connection, tenant: dict[str, uuid.UUID]) -> None:
    row_id = uuid.uuid4()
    conn.execute(
        sa.text(
            "insert into crm_interaction "
            "(id, org_id, company_id, type, occurred_at, summary) "
            "values (:id, :org_id, :company_id, :type, :occurred_at, :summary)"
        ),
        {
            "id": row_id,
            "org_id": tenant["org_id"],
            "company_id": tenant["company_id"],
            "type": "call",
            "occurred_at": OCCURRED_AT,
            "summary": VALID_SUMMARY,
        },
    )
    stored = conn.execute(
        sa.text("select source from crm_interaction where id = :id"), {"id": row_id}
    ).scalar_one()
    assert stored == "manual"


def test_company_foreign_key_is_enforced(conn: sa.Connection, tenant: dict[str, uuid.UUID]) -> None:
    assert_rejected(conn, tenant, 'fk_crm_interaction_company_id', company_id=uuid.uuid4())


def test_contact_foreign_key_is_enforced(conn: sa.Connection, tenant: dict[str, uuid.UUID]) -> None:
    assert_rejected(conn, tenant, 'fk_crm_interaction_contact_id', contact_id=uuid.uuid4())


def test_merged_into_self_reference_is_enforced(
    conn: sa.Connection, tenant: dict[str, uuid.UUID]
) -> None:
    original = insert_row(conn, tenant)
    insert_row(conn, tenant, merged_into_id=original)
    assert count_rows(conn, tenant) == 2
    assert_rejected(conn, tenant, 'fk_crm_interaction_merged_into_id', merged_into_id=uuid.uuid4())


def test_lead_and_opportunity_columns_hold_ids_without_foreign_keys(
    conn: sa.Connection, tenant: dict[str, uuid.UUID]
) -> None:
    """Later tickets own those tables, so the columns accept any UUID."""
    insert_row(conn, tenant, lead_id=uuid.uuid4(), opportunity_id=uuid.uuid4())
    assert count_rows(conn, tenant) == 1