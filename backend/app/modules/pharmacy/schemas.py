from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.core.schemas import ORMModel


class ItemCategoryCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    parent_id: uuid.UUID | None = None
    name_en: str = Field(min_length=2, max_length=150)
    name_ar: str = Field(min_length=2, max_length=150)


class ItemCategoryOut(ORMModel):
    id: uuid.UUID
    code: str
    parent_id: uuid.UUID | None
    name_en: str
    name_ar: str


class DosageFormCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name_en: str = Field(min_length=2, max_length=120)
    name_ar: str = Field(min_length=2, max_length=120)


class DosageFormOut(ORMModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str


class PharmacyItemCreate(BaseModel):
    item_code: str = Field(min_length=1, max_length=50)
    barcode: str | None = Field(default=None, max_length=80)
    trade_name_en: str = Field(min_length=1, max_length=200)
    trade_name_ar: str = Field(min_length=1, max_length=200)
    scientific_name: str | None = None
    category_id: uuid.UUID | None = None
    dosage_form_id: uuid.UUID | None = None
    strength: str | None = None
    base_uom: str = "unit"
    pack_uom: str = "box"
    pack_size: int = Field(default=1, ge=1)
    cost_price: Decimal = Field(default=Decimal("0"), ge=0)
    sale_price: Decimal = Field(default=Decimal("0"), ge=0)
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    reorder_level: Decimal = Field(default=Decimal("0"), ge=0)
    is_narcotic: bool = False
    is_refrigerated: bool = False
    requires_prescription: bool = False
    is_consumable: bool = False


class PharmacyItemOut(ORMModel):
    id: uuid.UUID
    item_code: str
    barcode: str | None
    trade_name_en: str
    trade_name_ar: str
    scientific_name: str | None
    strength: str | None
    base_uom: str
    pack_uom: str
    pack_size: int
    cost_price: Decimal
    sale_price: Decimal
    tax_rate: Decimal
    reorder_level: Decimal
    is_narcotic: bool
    is_refrigerated: bool
    requires_prescription: bool
    is_consumable: bool
    is_active: bool


class SupplierCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name_en: str = Field(min_length=2, max_length=180)
    name_ar: str = Field(min_length=2, max_length=180)
    tax_number: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    credit_days: int = Field(default=30, ge=0)


class SupplierOut(ORMModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str
    tax_number: str | None
    phone: str | None
    credit_days: int
    is_active: bool


class BatchOut(ORMModel):
    id: uuid.UUID
    item_id: uuid.UUID
    warehouse_location_id: uuid.UUID
    lot_number: str
    expiry_date: date
    unit_cost: Decimal
    qty_on_hand: Decimal
    qty_reserved: Decimal
    is_blocked: bool


class PurchaseOrderItemInput(BaseModel):
    item_id: uuid.UUID
    qty_ordered: Decimal = Field(gt=0)
    unit_cost: Decimal = Field(ge=0)


class PurchaseOrderCreate(BaseModel):
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    warehouse_location_id: uuid.UUID
    order_date: date
    expected_date: date | None = None
    notes: str | None = None
    items: list[PurchaseOrderItemInput] = Field(min_length=1)


class PurchaseOrderOut(ORMModel):
    id: uuid.UUID
    po_no: str
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    warehouse_location_id: uuid.UUID
    order_date: date
    status: str
    total_amount: Decimal


class GRNItemInput(BaseModel):
    item_id: uuid.UUID
    lot_number: str = Field(min_length=1, max_length=80)
    expiry_date: date
    qty_received: Decimal = Field(gt=0)
    bonus_qty: Decimal = Field(default=Decimal("0"), ge=0)
    unit_cost: Decimal = Field(ge=0)


class GRNCreate(BaseModel):
    branch_id: uuid.UUID
    po_id: uuid.UUID | None = None
    supplier_id: uuid.UUID
    warehouse_location_id: uuid.UUID
    supplier_invoice_no: str | None = None
    items: list[GRNItemInput] = Field(min_length=1)


class GRNOut(ORMModel):
    id: uuid.UUID
    grn_no: str
    supplier_id: uuid.UUID
    warehouse_location_id: uuid.UUID
    received_at: datetime
    status: str
    total_cost: Decimal
    journal_entry_id: uuid.UUID | None


class GDNItemInput(BaseModel):
    item_id: uuid.UUID
    qty: Decimal = Field(gt=0)


class GDNCreate(BaseModel):
    branch_id: uuid.UUID
    warehouse_location_id: uuid.UUID
    target_location_id: uuid.UUID | None = None
    patient_id: uuid.UUID | None = None
    surgery_id: uuid.UUID | None = None
    prescription_id: uuid.UUID | None = None
    items: list[GDNItemInput] = Field(min_length=1)


class GDNOut(ORMModel):
    id: uuid.UUID
    gdn_no: str
    warehouse_location_id: uuid.UUID
    target_location_id: uuid.UUID | None
    issued_at: datetime
    status: str
    total_cost: Decimal
    journal_entry_id: uuid.UUID | None


class RequisitionItemInput(BaseModel):
    item_id: uuid.UUID
    qty_requested: Decimal = Field(gt=0)


class RequisitionCreate(BaseModel):
    requesting_location_id: uuid.UUID
    supplying_warehouse_id: uuid.UUID
    notes: str | None = None
    items: list[RequisitionItemInput] = Field(min_length=1)


class StockTransferItemInput(BaseModel):
    item_id: uuid.UUID
    qty: Decimal = Field(gt=0)


class StockTransferCreate(BaseModel):
    branch_id: uuid.UUID
    from_warehouse_id: uuid.UUID
    to_warehouse_id: uuid.UUID
    notes: str | None = None
    items: list[StockTransferItemInput] = Field(min_length=1)


class StockTransferOut(ORMModel):
    id: uuid.UUID
    transfer_no: str
    from_warehouse_id: uuid.UUID
    to_warehouse_id: uuid.UUID
    status: str


class StockReturnItemInput(BaseModel):
    item_id: uuid.UUID
    batch_id: uuid.UUID
    qty: Decimal = Field(gt=0)
    unit_amount: Decimal = Field(ge=0)


class StockReturnCreate(BaseModel):
    branch_id: uuid.UUID
    return_type: Literal["purchase_return", "sales_return"]
    warehouse_location_id: uuid.UUID
    supplier_id: uuid.UUID | None = None
    pos_sale_id: uuid.UUID | None = None
    reason: str | None = None
    items: list[StockReturnItemInput] = Field(min_length=1)


class StocktakeCountInput(BaseModel):
    batch_id: uuid.UUID
    counted_qty: Decimal = Field(ge=0)


class StocktakeCreate(BaseModel):
    branch_id: uuid.UUID
    warehouse_location_id: uuid.UUID
    counts: list[StocktakeCountInput] = Field(min_length=1)


class PosCustomerCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=180)
    phone: str | None = None
    credit_limit: Decimal = Field(default=Decimal("0"), ge=0)
    linked_patient_id: uuid.UUID | None = None


class PosCustomerOut(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    phone: str | None
    credit_limit: Decimal
    current_balance: Decimal
    is_active: bool


class PosSaleItemInput(BaseModel):
    item_id: uuid.UUID
    qty: Decimal = Field(gt=0)
    discount_amount: Decimal = Field(default=Decimal("0"), ge=0)


class PosSaleCreate(BaseModel):
    branch_id: uuid.UUID
    pharmacy_location_id: uuid.UUID
    customer_id: uuid.UUID | None = None
    patient_id: uuid.UUID | None = None
    prescription_id: uuid.UUID | None = None
    payment_type: Literal["cash", "card", "credit", "split"] = "cash"
    discount_amount: Decimal = Field(default=Decimal("0"), ge=0)
    paid_amount: Decimal = Field(default=Decimal("0"), ge=0)
    items: list[PosSaleItemInput] = Field(min_length=1)


class PosSaleOut(ORMModel):
    id: uuid.UUID
    sale_no: str
    pharmacy_location_id: uuid.UUID
    customer_id: uuid.UUID | None
    payment_type: str
    subtotal: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    change_amount: Decimal
    credit_amount: Decimal
    status: str
    sold_at: datetime
    journal_entry_id: uuid.UUID | None


class CustomerPaymentCreate(BaseModel):
    branch_id: uuid.UUID
    customer_id: uuid.UUID
    cashbox_id: uuid.UUID | None = None
    amount: Decimal = Field(gt=0)


class SupplierPaymentCreate(BaseModel):
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    grn_id: uuid.UUID | None = None
    amount: Decimal = Field(gt=0)
