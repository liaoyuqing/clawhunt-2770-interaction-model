"""Import every mapped class so Alembic metadata is complete."""

from crm.models.base import Base
from crm.models.company import CrmCompany
from crm.models.contact import CrmContact
from crm.models.interaction import CrmInteraction

__all__ = ["Base", "CrmCompany", "CrmContact", "CrmInteraction"]
