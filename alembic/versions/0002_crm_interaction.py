"""crm_interaction table, constraints and indexes

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13

Creates the interaction record table (ticket S2-CRM-004) with:

* CHECK duration_minutes BETWEEN 0 AND 1440
* CHECK char_length(summary) BETWEEN 1 AND 5000
* CHECK type IN (visit, call, wechat, meeting, event, email, other)
* CHECK source IN (manual, import, system)
* (org_id, company_id, occurred_at DESC) and two sibling btree indexes
* GIN trigram index on summary for keyword search

pg_trgm is created defensively: the extension may already be installed by the
platform baseline, in which case CREATE EXTENSION IF NOT EXISTS is a no-op.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

INTERACTION_TYPES = ("visit", "call", "wechat", "meeting", "event", "email", "other")
INTERACTION_SOURCES = ("manual", "import", "system")


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join("'" + value + "'" for value in values)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "crm_interaction",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("next_action", sa.String(length=200), nullable=True),
        sa.Column("next_action_due", sa.Date(), nullable=True),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "source",
            sa.String(length=20),
            server_default=sa.text("'manual'"),
            nullable=False,
        ),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("merged_into_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "duration_minutes BETWEEN 0 AND 1440",
            name="ck_crm_interaction_duration_minutes",
        ),
        sa.CheckConstraint(
            "char_length(summary) BETWEEN 1 AND 5000",
            name="ck_crm_interaction_summary_length",
        ),
        sa.CheckConstraint(
            "type IN (" + _quoted(INTERACTION_TYPES) + ")",
            name="ck_crm_interaction_type",
        ),
        sa.CheckConstraint(
            "source IN (" + _quoted(INTERACTION_SOURCES) + ")",
            name="ck_crm_interaction_source",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["crm_company.id"],
            name="fk_crm_interaction_company_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"],
            ["crm_contact.id"],
            name="fk_crm_interaction_contact_id",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["merged_into_id"],
            ["crm_interaction.id"],
            name="fk_crm_interaction_merged_into_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_crm_interaction_org_company_occurred_at",
        "crm_interaction",
        ["org_id", "company_id", sa.text("occurred_at DESC")],
    )
    op.create_index(
        "ix_crm_interaction_org_contact_occurred_at",
        "crm_interaction",
        ["org_id", "contact_id", sa.text("occurred_at DESC")],
    )
    op.create_index(
        "ix_crm_interaction_org_owner_occurred_at",
        "crm_interaction",
        ["org_id", "owner_user_id", sa.text("occurred_at DESC")],
    )
    op.create_index(
        "ix_crm_interaction_summary_trgm",
        "crm_interaction",
        ["summary"],
        postgresql_using="gin",
        postgresql_ops={"summary": "gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_crm_interaction_summary_trgm", table_name="crm_interaction")
    op.drop_index(
        "ix_crm_interaction_org_owner_occurred_at", table_name="crm_interaction"
    )
    op.drop_index(
        "ix_crm_interaction_org_contact_occurred_at", table_name="crm_interaction"
    )
    op.drop_index(
        "ix_crm_interaction_org_company_occurred_at", table_name="crm_interaction"
    )
    op.drop_table("crm_interaction")
