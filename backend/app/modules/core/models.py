from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.base_model import (
    JSON_VARIANT,
    MONEY_TYPE,
    AuditedMasterMixin,
    Base,
    LedgerRecordMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utc_now,
)


class HospitalSettings(AuditedMasterMixin, Base):
    """White-label branding, currency, locale, app mode, and toggleable module configuration."""

    __tablename__ = "hospital_settings"
    __table_args__ = (
        CheckConstraint("app_mode IN ('his', 'pharmacy')", name="valid_app_mode"),
        CheckConstraint("default_locale IN ('ar', 'en')", name="valid_locale"),
        {"schema": "core"},
    )

    hospital_name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    hospital_name_ar: Mapped[str] = mapped_column(String(200), nullable=False)
    pharmacy_brand_en: Mapped[str] = mapped_column(
        String(200), nullable=False, default="Saitech Pharmacy"
    )
    pharmacy_brand_ar: Mapped[str] = mapped_column(
        String(200), nullable=False, default="صيدلية سايتك"
    )
    accountant_brand_en: Mapped[str] = mapped_column(
        String(200), nullable=False, default="Accountant"
    )
    accountant_brand_ar: Mapped[str] = mapped_column(
        String(200), nullable=False, default="المحاسب"
    )
    logo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    tax_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    license_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    address_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_ar: Mapped[str | None] = mapped_column(Text, nullable=True)
    currency_code: Mapped[str] = mapped_column(String(10), nullable=False, default="SAR")
    currency_symbol: Mapped[str] = mapped_column(String(16), nullable=False, default="SAR")
    currency_decimals: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    default_locale: Mapped[str] = mapped_column(String(5), nullable=False, default="ar")
    app_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="his")
    enabled_modules: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT,
        nullable=False,
        default=lambda: {
            "dialysis": True,
            "ophthalmology": True,
            "endoscopy": True,
            "obgyn_neonatology": True,
            "cardiology_echo": True,
            "physiotherapy": True,
            "clinical_nutrition": True,
        },
    )
    print_header_note_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    print_header_note_ar: Mapped[str | None] = mapped_column(Text, nullable=True)
    print_footer_note_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    print_footer_note_ar: Mapped[str | None] = mapped_column(Text, nullable=True)


class Branch(AuditedMasterMixin, Base):
    """Hospital or standalone pharmacy branch."""

    __tablename__ = "branches"
    __table_args__ = ({"schema": "core"},)

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    address_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_ar: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_main: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    locations: Mapped[list["Location"]] = relationship(back_populates="branch")


class Location(AuditedMasterMixin, Base):
    """Operational unit: clinic, ward, OT, lab, pharmacy, central warehouse, or admin office."""

    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("branch_id", "code", name="uq_locations_branch_code"),
        CheckConstraint(
            "location_type IN ('reception','clinic','ward','ot','lab','pharmacy',"
            "'warehouse','radiology','finance','hr','specialty','admin')",
            name="valid_location_type",
        ),
        {"schema": "core"},
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    parent_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    location_type: Mapped[str] = mapped_column(String(30), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    branch: Mapped["Branch"] = relationship(back_populates="locations")


class User(AuditedMasterMixin, Base):
    """System user or LIS analyzer service account."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("locale IN ('ar', 'en')", name="valid_user_locale"),
        {"schema": "core"},
    )

    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(150), unique=True, nullable=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    full_name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    locale: Mapped[str] = mapped_column(String(5), nullable=False, default="ar")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_superuser: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_service_account: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.branches.id", ondelete="SET NULL"),
        nullable=True,
    )
    staff_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hr.employees.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user_roles: Mapped[list["UserRole"]] = relationship(
        back_populates="user",
        foreign_keys="UserRole.user_id",
        cascade="all, delete-orphan",
    )
    user_locations: Mapped[list["UserLocation"]] = relationship(
        back_populates="user",
        foreign_keys="UserLocation.user_id",
        cascade="all, delete-orphan",
    )
    approval_levels: Mapped[list["UserApprovalLevel"]] = relationship(
        back_populates="user",
        foreign_keys="UserApprovalLevel.user_id",
        cascade="all, delete-orphan",
    )


class Role(AuditedMasterMixin, Base):
    """RBAC Role."""

    __tablename__ = "roles"
    __table_args__ = ({"schema": "core"},)

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    role_permissions: Mapped[list["RolePermission"]] = relationship(
        back_populates="role",
        cascade="all, delete-orphan",
    )


class Permission(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Granular RBAC permission key."""

    __tablename__ = "permissions"
    __table_args__ = ({"schema": "core"},)

    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class RolePermission(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Mapping between RBAC Role and Permission."""

    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
        {"schema": "core"},
    )

    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.permissions.id", ondelete="CASCADE"),
        nullable=False,
    )

    role: Mapped["Role"] = relationship(back_populates="role_permissions")
    permission: Mapped["Permission"] = relationship()


class UserRole(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Assigns a role to a user optionally scoped to a branch."""

    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", "branch_id", name="uq_user_role_branch"),
        {"schema": "core"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.branches.id", ondelete="CASCADE"),
        nullable=True,
    )

    user: Mapped["User"] = relationship(back_populates="user_roles", foreign_keys=[user_id])
    role: Mapped["Role"] = relationship()


class UserLocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """UserLocations: multi-department/warehouse/clinic access restriction per user."""

    __tablename__ = "user_locations"
    __table_args__ = (
        UniqueConstraint("user_id", "location_id", name="uq_user_location"),
        {"schema": "core"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.locations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_view: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    can_transact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    user: Mapped["User"] = relationship(back_populates="user_locations", foreign_keys=[user_id])
    location: Mapped["Location"] = relationship()


class UserApprovalLevel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """UserApprovalLevel: multi-level workflow authorization and monetary limit per user."""

    __tablename__ = "user_approval_levels"
    __table_args__ = (
        UniqueConstraint("user_id", "workflow_code", "approval_level", name="uq_user_workflow_level"),
        CheckConstraint("approval_level >= 1", name="positive_approval_level"),
        {"schema": "core"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workflow_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    approval_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_amount: Mapped[Decimal | None] = mapped_column(MONEY_TYPE, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    user: Mapped["User"] = relationship(back_populates="approval_levels", foreign_keys=[user_id])


class ApprovalLog(LedgerRecordMixin, Base):
    """Immutable log of multi-level workflow approvals/rejections."""

    __tablename__ = "approval_logs"
    __table_args__ = (
        CheckConstraint("decision IN ('approved', 'rejected', 'returned')", name="valid_decision"),
        {"schema": "core"},
    )

    workflow_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    approval_level: Mapped[int] = mapped_column(Integer, nullable=False)
    approver_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class RefreshToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Hashed refresh token store supporting token rotation and family revocation."""

    __tablename__ = "refresh_tokens"
    __table_args__ = ({"schema": "core"},)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    client_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)


class DocumentSequence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Atomic document numbering sequence per branch, document type, and optional fiscal year."""

    __tablename__ = "document_sequences"
    __table_args__ = (
        UniqueConstraint("branch_id", "doc_type", "fiscal_year", name="uq_seq_branch_type_year"),
        CheckConstraint("current_value >= 0", name="non_negative_seq_value"),
        CheckConstraint("padding >= 1 AND padding <= 12", name="valid_seq_padding"),
        CheckConstraint("reset_policy IN ('never', 'yearly')", name="valid_reset_policy"),
        {"schema": "core"},
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.branches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    doc_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    prefix: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    current_value: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    padding: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    reset_policy: Mapped[str] = mapped_column(String(16), nullable=False, default="never")
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class AuditLog(UUIDPrimaryKeyMixin, Base):
    """Immutable system-wide audit trail."""

    __tablename__ = "audit_logs"
    __table_args__ = ({"schema": "core"},)

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    schema_name: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    table_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    record_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    old_values: Mapped[dict[str, Any] | None] = mapped_column(JSON_VARIANT, nullable=True)
    new_values: Mapped[dict[str, Any] | None] = mapped_column(JSON_VARIANT, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )


class Attachment(AuditedMasterMixin, Base):
    """Centralized clinical, diagnostic, and HR document/image storage metadata."""

    __tablename__ = "attachments"
    __table_args__ = ({"schema": "core"},)

    entity_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    storage_key: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    caption: Mapped[str | None] = mapped_column(String(255), nullable=True)
