from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.core.schemas import ORMModel


class AccountCreate(BaseModel):
    account_code: str = Field(min_length=2, max_length=40)
    parent_id: uuid.UUID | None = None
    name_en: str = Field(min_length=2, max_length=180)
    name_ar: str = Field(min_length=2, max_length=180)
    account_type: Literal["asset", "liability", "equity", "revenue", "expense"]
    normal_balance: Literal["debit", "credit"]
    level: int = Field(default=2, ge=1, le=8)
    is_group: bool = False
    allow_direct_posting: bool = True


class AccountOut(ORMModel):
    id: uuid.UUID
    account_code: str
    parent_id: uuid.UUID | None
    name_en: str
    name_ar: str
    account_type: str
    normal_balance: str
    level: int
    is_group: bool
    allow_direct_posting: bool
    is_active: bool


class CostCenterOut(ORMModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str
    linked_location_id: uuid.UUID | None
    is_active: bool


class JournalLineInput(BaseModel):
    account_id: uuid.UUID
    cost_center_id: uuid.UUID | None = None
    debit: Decimal = Field(default=Decimal("0"), ge=0)
    credit: Decimal = Field(default=Decimal("0"), ge=0)
    memo: str | None = None


class JournalEntryCreate(BaseModel):
    branch_id: uuid.UUID
    entry_date: date
    description: str = Field(min_length=2)
    lines: list[JournalLineInput] = Field(min_length=2)


class JournalEntryOut(ORMModel):
    id: uuid.UUID
    entry_no: str
    branch_id: uuid.UUID
    entry_date: date
    source_module: str
    source_doc_type: str | None
    description: str
    status: str
    total_debit: Decimal
    total_credit: Decimal
    posted_at: datetime | None


class CashboxCreate(BaseModel):
    code: str
    branch_id: uuid.UUID
    name_en: str
    name_ar: str
    account_id: uuid.UUID | None = None
    currency_code: str = "SAR"


class CashboxOut(ORMModel):
    id: uuid.UUID
    code: str
    branch_id: uuid.UUID
    name_en: str
    name_ar: str
    account_id: uuid.UUID
    currency_code: str
    is_active: bool


class BankAccountCreate(BaseModel):
    code: str
    branch_id: uuid.UUID
    bank_name: str
    account_number: str
    iban: str | None = None
    account_id: uuid.UUID | None = None
    currency_code: str = "SAR"


class BankAccountOut(ORMModel):
    id: uuid.UUID
    code: str
    bank_name: str
    account_number: str
    iban: str | None
    account_id: uuid.UUID


class VoucherCreate(BaseModel):
    branch_id: uuid.UUID
    voucher_type: Literal["receipt", "payment"]
    payment_method: Literal["cash", "bank", "cheque"] = "cash"
    cashbox_id: uuid.UUID | None = None
    bank_account_id: uuid.UUID | None = None
    counterparty_account_id: uuid.UUID
    cost_center_id: uuid.UUID | None = None
    voucher_date: date
    amount: Decimal = Field(gt=0)
    description: str


class VoucherOut(ORMModel):
    id: uuid.UUID
    voucher_no: str
    voucher_type: str
    payment_method: str
    voucher_date: date
    amount: Decimal
    status: str
    journal_entry_id: uuid.UUID | None


class ChequeBookCreate(BaseModel):
    bank_account_id: uuid.UUID
    book_code: str
    start_number: int = Field(ge=1)
    end_number: int = Field(ge=1)


class ChequeCreate(BaseModel):
    cheque_number: str
    direction: Literal["incoming", "outgoing"]
    cheque_book_id: uuid.UUID | None = None
    bank_account_id: uuid.UUID | None = None
    bank_name: str
    drawer_or_payee: str
    issue_date: date
    due_date: date
    amount: Decimal = Field(gt=0)
    voucher_id: uuid.UUID | None = None


class ChequeOut(ORMModel):
    id: uuid.UUID
    cheque_number: str
    direction: str
    bank_name: str
    drawer_or_payee: str
    issue_date: date
    due_date: date
    amount: Decimal
    status: str


class FixedAssetCategoryCreate(BaseModel):
    code: str
    name_en: str
    name_ar: str
    useful_life_months: int = Field(gt=0)
    depreciation_method: Literal["straight_line", "declining"] = "straight_line"
    asset_account_id: uuid.UUID | None = None
    accum_depr_account_id: uuid.UUID | None = None
    depr_expense_account_id: uuid.UUID | None = None


class FixedAssetCreate(BaseModel):
    branch_id: uuid.UUID
    asset_code: str
    name_en: str
    name_ar: str
    category_id: uuid.UUID
    cost_center_id: uuid.UUID | None = None
    acquisition_date: date
    acquisition_cost: Decimal = Field(gt=0)
    salvage_value: Decimal = Field(default=Decimal("0"), ge=0)
    credit_account_id: uuid.UUID | None = None


class FixedAssetOut(ORMModel):
    id: uuid.UUID
    asset_code: str
    name_en: str
    name_ar: str
    acquisition_date: date
    acquisition_cost: Decimal
    salvage_value: Decimal
    accumulated_depreciation: Decimal
    net_book_value: Decimal
    status: str
