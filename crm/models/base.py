"""Declarative base and cross-table conventions for the CRM schema."""

from __future__ import annotations

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Explicit names keep DDL stable across environments and make Alembic
# autogenerate comparisons reproducible.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
}


class Base(DeclarativeBase):
    """Shared declarative base; every table lives in the default schema."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)