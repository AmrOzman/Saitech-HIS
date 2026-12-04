from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


# ------------------------------------------------------------------------------
# Auth & Session
# ------------------------------------------------------------------------------


class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=20)


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


# ------------------------------------------------------------------------------
# White-Label Hospital Settings
# ------------------------------------------------------------------------------


class PublicBrandingOut(ORMModel):
    hospital_name_en: str
    hospital_name_ar: str
    pharmacy_brand_en: str
    pharmacy_brand_ar: str
    accountant_brand_en: str
    accountant_brand_ar: str
    logo_path: str | None
    currency_code: str
    currency_symbol: str
    currency_decimals: int
    default_locale: Literal["ar", "en"]
    app_mode: Literal["his", "pharmacy"]
    enabled_modules: dict[str, bool]


class HospitalSettingsOut(PublicBrandingOut):
    id: uuid.UUID
    tax_number: str | None
    license_number: str | None
    phone: str | None
    email: str | None
    address_en: str | None
    address_ar: str | None
    print_header_note_en: str | None
    print_header_note_ar: str | None
    print_footer_note_en: str | None
    print_footer_note_ar: str | None
    updated_at: datetime


class HospitalSettingsUpdate(BaseModel):
    hospital_name_en: str | None = Field(default=None, min_length=2, max_length=200)
    hospital_name_ar: str | None = Field(default=None, min_length=2, max_length=200)
    pharmacy_brand_en: str | None = Field(default=None, min_length=2, max_length=200)
    pharmacy_brand_ar: str | None = Field(default=None, min_length=2, max_length=200)
    accountant_brand_en: str | None = Field(default=None, min_length=2, max_length=200)
    accountant_brand_ar: str | None = Field(default=None, min_length=2, max_length=200)
    logo_path: str | None = None
    tax_number: str | None = None
    license_number: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    address_en: str | None = None
    address_ar: str | None = None
    currency_code: str | None = Field(default=None, min_length=3, max_length=10)
    currency_symbol: str | None = Field(default=None, min_length=1, max_length=16)
    currency_decimals: int | None = Field(default=None, ge=0, le=4)
    default_locale: Literal["ar", "en"] | None = None
    app_mode: Literal["his", "pharmacy"] | None = None
    enabled_modules: dict[str, bool] | None = None
    print_header_note_en: str | None = None
    print_header_note_ar: str | None = None
    print_footer_note_en: str | None = None
    print_footer_note_ar: str | None = None


# ------------------------------------------------------------------------------
# Branches & Locations
# ------------------------------------------------------------------------------


class BranchCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name_en: str = Field(min_length=2, max_length=150)
    name_ar: str = Field(min_length=2, max_length=150)
    phone: str | None = None
    address_en: str | None = None
    address_ar: str | None = None
    is_main: bool = False


class BranchOut(ORMModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str
    phone: str | None
    address_en: str | None
    address_ar: str | None
    is_main: bool
    is_active: bool


LocationTypeLiteral = Literal[
    "reception",
    "clinic",
    "ward",
    "ot",
    "lab",
    "pharmacy",
    "warehouse",
    "radiology",
    "finance",
    "hr",
    "specialty",
    "admin",
]


class LocationCreate(BaseModel):
    branch_id: uuid.UUID
    parent_location_id: uuid.UUID | None = None
    code: str = Field(min_length=2, max_length=40)
    name_en: str = Field(min_length=2, max_length=150)
    name_ar: str = Field(min_length=2, max_length=150)
    location_type: LocationTypeLiteral
    create_linked_cost_center: bool = True


class LocationOut(ORMModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    parent_location_id: uuid.UUID | None
    code: str
    name_en: str
    name_ar: str
    location_type: str
    is_active: bool


# ------------------------------------------------------------------------------
# RBAC, UserLocations & UserApprovalLevel
# ------------------------------------------------------------------------------


class PermissionOut(ORMModel):
    id: uuid.UUID
    code: str
    module: str
    name_en: str
    name_ar: str
    description: str | None


class RoleCreate(BaseModel):
    code: str = Field(min_length=2, max_length=50)
    name_en: str = Field(min_length=2, max_length=120)
    name_ar: str = Field(min_length=2, max_length=120)
    description: str | None = None
    permission_codes: list[str] = Field(default_factory=list)


class RoleOut(ORMModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str
    description: str | None
    is_system: bool


class RolePermissionsUpdate(BaseModel):
    permission_codes: list[str]


class UserLocationInput(BaseModel):
    location_id: uuid.UUID
    is_default: bool = False
    can_view: bool = True
    can_transact: bool = True


class UserLocationOut(ORMModel):
    id: uuid.UUID
    location_id: uuid.UUID
    is_default: bool
    can_view: bool
    can_transact: bool


class UserApprovalLevelInput(BaseModel):
    workflow_code: str = Field(min_length=2, max_length=60)
    approval_level: int = Field(ge=1, le=10)
    max_amount: Decimal | None = Field(default=None, ge=0)
    is_active: bool = True


class UserApprovalLevelOut(ORMModel):
    id: uuid.UUID
    workflow_code: str
    approval_level: int
    max_amount: Decimal | None
    is_active: bool


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    email: EmailStr | None = None
    password: str = Field(min_length=8, max_length=128)
    full_name_en: str = Field(min_length=2, max_length=150)
    full_name_ar: str = Field(min_length=2, max_length=150)
    locale: Literal["ar", "en"] = "ar"
    is_service_account: bool = False
    must_change_password: bool = False
    default_branch_id: uuid.UUID | None = None
    role_codes: list[str] = Field(default_factory=list)
    locations: list[UserLocationInput] = Field(default_factory=list)
    approval_levels: list[UserApprovalLevelInput] = Field(default_factory=list)


class UserUpdate(BaseModel):
    email: EmailStr | None = None
    full_name_en: str | None = Field(default=None, min_length=2, max_length=150)
    full_name_ar: str | None = Field(default=None, min_length=2, max_length=150)
    locale: Literal["ar", "en"] | None = None
    is_active: bool | None = None
    default_branch_id: uuid.UUID | None = None
    new_password: str | None = Field(default=None, min_length=8, max_length=128)


class UserOut(ORMModel):
    id: uuid.UUID
    username: str
    email: str | None
    full_name_en: str
    full_name_ar: str
    locale: str
    is_active: bool
    is_superuser: bool
    is_service_account: bool
    must_change_password: bool
    default_branch_id: uuid.UUID | None
    last_login_at: datetime | None


class UserRolesUpdate(BaseModel):
    role_codes: list[str]
    branch_id: uuid.UUID | None = None


class CurrentUserProfileOut(BaseModel):
    user: UserOut
    roles: list[str]
    permissions: list[str]
    locations: list[UserLocationOut]
    approval_levels: list[UserApprovalLevelOut]
    branding: PublicBrandingOut


# ------------------------------------------------------------------------------
# Document Sequences & Audit Logs
# ------------------------------------------------------------------------------


class DocumentSequenceOut(ORMModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    doc_type: str
    prefix: str
    current_value: int
    padding: int
    reset_policy: str
    fiscal_year: int


class AuditLogOut(ORMModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    action: str
    schema_name: str
    table_name: str
    record_id: str
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None
    ip_address: str | None
    user_agent: str | None
    created_at: datetime
