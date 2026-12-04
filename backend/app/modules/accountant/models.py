from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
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
    MONEY_TYPE,
    AuditedMasterMixin,
    Base,
    LedgerRecordMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class FiscalYear(AuditedMasterMixin, Base):
    __tablename__ = "fiscal_years"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="valid_fy_dates"),
        {"schema": "accountant"},
    )

    year_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    periods: Mapped[list["FiscalPeriod"]] = relationship(
        back_populates="fiscal_year", cascade="all, delete-orphan"
    )


class FiscalPeriod(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "fiscal_periods"
    __table_args__ = (
        UniqueConstraint("fiscal_year_id", "period_number", name="uq_fy_period_num"),
        {"schema": "accountant"},
    )

    fiscal_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.fiscal_years.id", ondelete="CASCADE"),
        nullable=False,
    )
    period_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    fiscal_year: Mapped["FiscalYear"] = relationship(back_populates="periods")


class Account(AuditedMasterMixin, Base):
    """Hierarchical Chart of Accounts (Main & Sub-accounts)."""

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense')",
            name="valid_account_type",
        ),
        CheckConstraint("normal_balance IN ('debit', 'credit')", name="valid_normal_balance"),
        {"schema": "accountant"},
    )

    account_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    name_en: Mapped[str] = mapped_column(String(180), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    account_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    normal_balance: Mapped[str] = mapped_column(String(10), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_group: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allow_direct_posting: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class CostCenter(AuditedMasterMixin, Base):
    """Cost centers linked automatically to hospital departments, clinics, and pharmacies."""

    __tablename__ = "cost_centers"
    __table_args__ = ({"schema": "accountant"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.cost_centers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    linked_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.locations.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PostingRule(AuditedMasterMixin, Base):
    """Dynamic GL account resolution by semantic code (zero hardcoded account IDs)."""

    __tablename__ = "posting_rules"
    __table_args__ = ({"schema": "accountant"},)

    rule_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )


class JournalEntry(LedgerRecordMixin, Base):
    """Double-entry General Ledger header."""

    __tablename__ = "journal_entries"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'posted', 'reversed')", name="valid_je_status"),
        CheckConstraint("total_debit >= 0 AND total_credit >= 0", name="non_neg_je_totals"),
        {"schema": "accountant"},
    )

    entry_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("core.branches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    period_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.fiscal_periods.id", ondelete="RESTRICT"),
        nullable=False,
    )
    entry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    source_module: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    source_doc_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", index=True)
    total_debit: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    total_credit: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    posted_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=True
    )
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )

    lines: Mapped[list["JournalLine"]] = relationship(
        back_populates="journal_entry", cascade="all, delete-orphan"
    )


class JournalLine(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """General Ledger entry line item."""

    __tablename__ = "journal_lines"
    __table_args__ = (
        CheckConstraint(
            "debit >= 0 AND credit >= 0 AND NOT (debit > 0 AND credit > 0) AND (debit > 0 OR credit > 0)",
            name="valid_debit_or_credit",
        ),
        {"schema": "accountant"},
    )

    journal_entry_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.accounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cost_center_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.cost_centers.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    debit: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    credit: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    partner_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    partner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(255), nullable=True)

    journal_entry: Mapped["JournalEntry"] = relationship(back_populates="lines")


class Cashbox(AuditedMasterMixin, Base):
    __tablename__ = "cashboxes"
    __table_args__ = ({"schema": "accountant"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.accounts.id", ondelete="RESTRICT"), nullable=False
    )
    custodian_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="SET NULL"), nullable=True
    )
    currency_code: Mapped[str] = mapped_column(String(10), nullable=False, default="SAR")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class BankAccount(AuditedMasterMixin, Base):
    __tablename__ = "bank_accounts"
    __table_args__ = ({"schema": "accountant"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    bank_name: Mapped[str] = mapped_column(String(150), nullable=False)
    account_number: Mapped[str] = mapped_column(String(64), nullable=False)
    iban: Mapped[str | None] = mapped_column(String(64), nullable=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.accounts.id", ondelete="RESTRICT"), nullable=False
    )
    currency_code: Mapped[str] = mapped_column(String(10), nullable=False, default="SAR")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Voucher(LedgerRecordMixin, Base):
    """Receipt and Payment Vouchers."""

    __tablename__ = "vouchers"
    __table_args__ = (
        CheckConstraint("voucher_type IN ('receipt', 'payment')", name="valid_voucher_type"),
        CheckConstraint("payment_method IN ('cash', 'bank', 'cheque')", name="valid_v_pm"),
        CheckConstraint("amount > 0", name="positive_voucher_amount"),
        {"schema": "accountant"},
    )

    voucher_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    voucher_type: Mapped[str] = mapped_column(String(16), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(16), nullable=False)
    cashbox_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.cashboxes.id", ondelete="RESTRICT"), nullable=True
    )
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.bank_accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    counterparty_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.accounts.id", ondelete="RESTRICT"), nullable=False
    )
    cost_center_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.cost_centers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    partner_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    partner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    voucher_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="posted")
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )


class ChequeBook(AuditedMasterMixin, Base):
    __tablename__ = "cheque_books"
    __table_args__ = ({"schema": "accountant"},)

    bank_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.bank_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    book_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    start_number: Mapped[int] = mapped_column(Integer, nullable=False)
    end_number: Mapped[int] = mapped_column(Integer, nullable=False)
    next_number: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Cheque(LedgerRecordMixin, Base):
    """Cheque lifecycle tracking (under collection, deposited, cleared, bounced)."""

    __tablename__ = "cheques"
    __table_args__ = (
        CheckConstraint("direction IN ('incoming', 'outgoing')", name="valid_cheque_dir"),
        CheckConstraint(
            "status IN ('under_collection', 'deposited', 'cleared', 'bounced', 'cancelled')",
            name="valid_cheque_status",
        ),
        {"schema": "accountant"},
    )

    cheque_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    cheque_book_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.cheque_books.id", ondelete="RESTRICT"),
        nullable=True,
    )
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.bank_accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    bank_name: Mapped[str] = mapped_column(String(150), nullable=False)
    drawer_or_payee: Mapped[str] = mapped_column(String(180), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="under_collection")
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.vouchers.id", ondelete="RESTRICT"), nullable=True
    )
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )


class FixedAssetCategory(AuditedMasterMixin, Base):
    __tablename__ = "fixed_asset_categories"
    __table_args__ = ({"schema": "accountant"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    useful_life_months: Mapped[int] = mapped_column(Integer, nullable=False)
    depreciation_method: Mapped[str] = mapped_column(
        String(20), nullable=False, default="straight_line"
    )
    asset_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.accounts.id", ondelete="RESTRICT"), nullable=False
    )
    accum_depr_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.accounts.id", ondelete="RESTRICT"), nullable=False
    )
    depr_expense_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.accounts.id", ondelete="RESTRICT"), nullable=False
    )


class FixedAsset(AuditedMasterMixin, Base):
    __tablename__ = "fixed_assets"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'disposed', 'fully_depreciated')", name="valid_asset_status"
        ),
        {"schema": "accountant"},
    )

    asset_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(180), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.fixed_asset_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    cost_center_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.cost_centers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    acquisition_date: Mapped[date] = mapped_column(Date, nullable=False)
    acquisition_cost: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    salvage_value: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    accumulated_depreciation: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    net_book_value: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class FixedAssetTransaction(LedgerRecordMixin, Base):
    __tablename__ = "fixed_asset_transactions"
    __table_args__ = (
        CheckConstraint("tx_type IN ('addition', 'depreciation', 'disposal')", name="valid_fat_tx"),
        {"schema": "accountant"},
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.fixed_assets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    tx_type: Mapped[str] = mapped_column(String(20), nullable=False)
    tx_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
