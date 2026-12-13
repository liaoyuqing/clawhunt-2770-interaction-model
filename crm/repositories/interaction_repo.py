"""Read helpers for crm_interaction.

list_recent_by_company is the query behind the company 360 view: the newest 20
interactions of one company inside one tenant. It is shaped so PostgreSQL can
walk ix_crm_interaction_org_company_occurred_at directly (tenant prefix, company
equality, descending occurred_at) without a separate sort node.
"""

from __future__ import annotations

import uuid

import sqlalchemy as sa
from sqlalchemy.orm import Session

from crm.models.interaction import CrmInteraction

RECENT_LIMIT = 20


def list_recent_by_company(
    session: Session,
    *,
    org_id: uuid.UUID,
    company_id: uuid.UUID,
    limit: int = RECENT_LIMIT,
) -> list[CrmInteraction]:
    """Newest limit interactions of one company, newest first."""
    stmt = (
        sa.select(CrmInteraction)
        .where(
            CrmInteraction.org_id == org_id,
            CrmInteraction.company_id == company_id,
            CrmInteraction.deleted_at.is_(None),
        )
        .order_by(CrmInteraction.occurred_at.desc())
        .limit(limit)
    )
    return list(session.scalars(stmt))


def count_by_company(
    session: Session,
    *,
    org_id: uuid.UUID,
    company_id: uuid.UUID,
) -> int:
    """Number of live (not soft deleted) interactions of one company."""
    stmt = (
        sa.select(sa.func.count())
        .select_from(CrmInteraction)
        .where(
            CrmInteraction.org_id == org_id,
            CrmInteraction.company_id == company_id,
            CrmInteraction.deleted_at.is_(None),
        )
    )
    return int(session.scalar(stmt) or 0)
