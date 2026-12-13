"""Query helpers for the CRM model layer."""

from crm.repositories.interaction_repo import count_by_company, list_recent_by_company

__all__ = ["count_by_company", "list_recent_by_company"]
