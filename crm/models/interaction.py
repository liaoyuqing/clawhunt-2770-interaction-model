"""``crm_interaction``: one row per contact between staff and a member company.

Business scope (ticket S2-CRM-004): record every touch point of a member
company / contact - visit, call, WeChat conversation, meeting, event
attendance, email or other - together with when it happened, how long it took,
the written summary and the agreed next action.

Design notes
------------
* ``org_id`` / ``site_id`` are the tenant scope of the platform; ``org_id`` leads
  every query index because every screen is tenant scoped.
* ``lead_id`` and ``opportunity_id`` are stored as plain UUID columns on purpose:
  the lead and opportunity tables are created by later tickets, so their
  foreign keys are added by those migrations. No FK is declared here.
* ``merged_into_id`` is a self reference used when two interaction rows are
  de-duplicated; the surviving row is the merge target.
* The 1440 minute ceiling (24h) and the 1..5000 character summary window are
  enforced by the database, not only by the application, so imports and direct
  SQL writes cannot bypass them.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from crm.models.base import Base

INTERACTION_TYPES: tuple[str, ...] = (
    "visit",
    "call",
    "wechat",
    "meeting",
    "event",
    "email",
    "other",
)

INTERACTION_SOURCES: tuple[str, ...] = ("manual", "import", "system")

_TYPE_LIST = ", ".join(f"'{value}'" for value in INTERACTION_TYPES)
_SOURCE_LIST = ", ".join(f"'{value}'" for value in INTERACTION_SOURCES)


class CrmInteraction(Base):
    """A single recorded contact with a member company."""

    __tablename__ = "crm_interaction"
    __table_args__ = (
        CheckConstraint(
            "duration_minutes BETWEEN 0 AND 1440",
            name="ck_crm_interaction_duration_minutes",
        ),
        CheckConstraint(
            "char_length(summary) BETWEEN 1 AND 5000",
            name="ck_crm_interaction_summary_length",
        ),
        CheckConstraint(f"type IN ({_TYPE_LIST})", name="ck_crm_interaction_type"),
        CheckConstraint(f"source IN ({_SOURCE_LIST})", name="ck_crm_interaction_source"),
        # The trailing column is written as a DESC expression so that the
        # metadata stringifies exactly like the reflected index; otherwise
        # "alembic check" reports the sort order as drift. All three indexes
        # exist to serve "newest N interactions of this company / contact /
        # owner" without sorting.
        Index(
            "ix_crm_interaction_org_company_occurred_at",
            "org_id",
            "company_id",
            text("occurred_at DESC"),
        ),
        Index(
            "ix_crm_interaction_org_contact_occurred_at",
            "org_id",
            "contact_id",
            text("occurred_at DESC"),
        ),
        Index(
            "ix_crm_interaction_org_owner_occurred_at",
            "org_id",
            "owner_user_id",
            text("occurred_at DESC"),
        ),
        Index(
            "ix_crm_interaction_summary_trgm",
            "summary",
            postgresql_using="gin",
            postgresql_ops={"summary": "gin_trgm_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("crm_company.id", name="fk_crm_interaction_company_id", ondelete="RESTRICT"),
        nullable=False,
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("crm_contact.id", name="fk_crm_interaction_contact_id", ondelete="SET NULL"),
    )

    type: Mapped[str] = mapped_column(String(20), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    next_action: Mapped[str | None] = mapped_column(String(200))
    next_action_due: Mapped[date | None] = mapped_column(Date)

    # Created by later tickets; columns only, no FK in this migration.
    lead_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    source: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'manual'")
    )
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("crm_interaction.id", name="fk_crm_interaction_merged_into_id", ondelete="SET NULL"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"CrmInteraction(id={self.id!r}, company_id={self.company_id!r}, "
            f"type={self.type!r}, occurred_at={self.occurred_at!r})"
        )
