from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, MetaData, Numeric, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

JSON_VARIANT = JSON().with_variant(JSONB(astext_type=None), "postgresql")
MONEY_TYPE = Numeric(18, 4)
QTY_TYPE = Numeric(18, 4)
RATE_TYPE = Numeric(10, 4)


def utc_now() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base with deterministic constraint naming across all 6 schemas."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {
        dict[str, Any]: JSON_VARIANT,
        Decimal: MONEY_TYPE,
    }


class UUIDPrimaryKeyMixin:
    """UUIDv4 primary key mixin (eliminates predictable or hardcoded integer IDs)."""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class TimestampMixin:
    """Automatic UTC created_at and updated_at tracking."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class UserAuditMixin:
    """Actor attribution linking row creation and modification to core.users."""

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.users.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.users.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
    )


class SoftDeleteMixin:
    """Soft-delete support for master records (never hard-delete referenced clinical/GL data)."""

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.users.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
        default=None,
    )

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


class VersionMixin:
    """Optimistic concurrency control counter."""

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class AuditedMasterMixin(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    UserAuditMixin,
    SoftDeleteMixin,
    VersionMixin,
):
    """Standard mixin for master entities."""


class LedgerRecordMixin(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    UserAuditMixin,
):
    """Standard mixin for append-only financial, stock, and clinical ledger records."""
