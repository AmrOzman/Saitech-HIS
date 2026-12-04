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
    QTY_TYPE,
    RATE_TYPE,
    AuditedMasterMixin,
    Base,
    LedgerRecordMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utc_now,
)


class ItemCategory(AuditedMasterMixin, Base):
    __tablename__ = "item_categories"
    __table_args__ = ({"schema": "pharmacy"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.item_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)


class DosageForm(AuditedMasterMixin, Base):
    __tablename__ = "dosage_forms"
    __table_args__ = ({"schema": "pharmacy"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(120), nullable=False)


class PharmacyItem(AuditedMasterMixin, Base):
    """Master drug and medical consumable item."""

    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("pack_size >= 1", name="positive_pack_size"),
        CheckConstraint("cost_price >= 0 AND sale_price >= 0", name="non_neg_prices"),
        {"schema": "pharmacy"},
    )

    item_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    barcode: Mapped[str | None] = mapped_column(String(80), unique=True, nullable=True, index=True)
    trade_name_en: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    trade_name_ar: Mapped[str] = mapped_column(String(200), nullable=False)
    scientific_name: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.item_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    dosage_form_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.dosage_forms.id", ondelete="SET NULL"),
        nullable=True,
    )
    strength: Mapped[str | None] = mapped_column(String(80), nullable=True)
    base_uom: Mapped[str] = mapped_column(String(30), nullable=False, default="unit")
    pack_uom: Mapped[str] = mapped_column(String(30), nullable=False, default="box")
    pack_size: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    cost_price: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    sale_price: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    tax_rate: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False, default=Decimal("0"))
    reorder_level: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False, default=Decimal("0"))
    is_narcotic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_refrigerated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_prescription: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_consumable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Supplier(AuditedMasterMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = ({"schema": "pharmacy"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(180), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    tax_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    payable_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    credit_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Batch(AuditedMasterMixin, Base):
    """Lot/Batch and Expiry Date stock per warehouse for strict FEFO deduction."""

    __tablename__ = "batches"
    __table_args__ = (
        UniqueConstraint(
            "item_id",
            "warehouse_location_id",
            "lot_number",
            "expiry_date",
            name="uq_batch_item_wh_lot_exp",
        ),
        CheckConstraint("qty_on_hand >= 0 AND qty_reserved >= 0", name="non_neg_batch_qty"),
        {"schema": "pharmacy"},
    )

    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    lot_number: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    unit_cost: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    qty_on_hand: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False, default=Decimal("0"))
    qty_reserved: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False, default=Decimal("0"))
    is_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class StockLedger(LedgerRecordMixin, Base):
    """Immutable inventory movement ledger."""

    __tablename__ = "stock_ledger"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('grn','gdn','pos_sale','pos_return','purchase_return',"
            "'transfer_in','transfer_out','adjustment','ot_consume','mar_dispense')",
            name="valid_stock_movement",
        ),
        {"schema": "pharmacy"},
    )

    warehouse_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.batches.id", ondelete="RESTRICT"), nullable=False
    )
    movement_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    ref_doc_type: Mapped[str] = mapped_column(String(40), nullable=False)
    ref_doc_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    qty_delta: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    balance_after: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)


class PurchaseOrder(LedgerRecordMixin, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','pending_approval','approved','partially_received','closed','cancelled')",
            name="valid_po_status",
        ),
        {"schema": "pharmacy"},
    )

    po_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    total_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        back_populates="purchase_order", cascade="all, delete-orphan"
    )


class PurchaseOrderItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "purchase_order_items"
    __table_args__ = ({"schema": "pharmacy"},)

    po_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    qty_ordered: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    qty_received: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False, default=Decimal("0"))
    unit_cost: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)

    purchase_order: Mapped["PurchaseOrder"] = relationship(back_populates="items")


class GoodsReceiptNote(LedgerRecordMixin, Base):
    __tablename__ = "goods_receipt_notes"
    __table_args__ = ({"schema": "pharmacy"},)

    grn_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    po_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.purchase_orders.id", ondelete="RESTRICT"),
        nullable=True,
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    supplier_invoice_no: Mapped[str | None] = mapped_column(String(80), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="posted")
    total_cost: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )

    items: Mapped[list["GRNItem"]] = relationship(
        back_populates="grn", cascade="all, delete-orphan"
    )


class GRNItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "grn_items"
    __table_args__ = ({"schema": "pharmacy"},)

    grn_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.goods_receipt_notes.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.batches.id", ondelete="RESTRICT"), nullable=True
    )
    lot_number: Mapped[str] = mapped_column(String(80), nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    qty_received: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    bonus_qty: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False, default=Decimal("0"))
    unit_cost: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)

    grn: Mapped["GoodsReceiptNote"] = relationship(back_populates="items")


class GoodsDeliveryNote(LedgerRecordMixin, Base):
    """Goods Delivery / Issue Note (ward/OT/patient/prescription dispensing)."""

    __tablename__ = "goods_delivery_notes"
    __table_args__ = ({"schema": "pharmacy"},)

    gdn_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    target_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="SET NULL"), nullable=True
    )
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.patients.id", ondelete="RESTRICT", use_alter=True),
        nullable=True,
    )
    surgery_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.surgeries.id", ondelete="RESTRICT", use_alter=True),
        nullable=True,
    )
    prescription_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.prescriptions.id", ondelete="RESTRICT", use_alter=True),
        nullable=True,
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="posted")
    total_cost: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )

    items: Mapped[list["GDNItem"]] = relationship(
        back_populates="gdn", cascade="all, delete-orphan"
    )


class GDNItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "gdn_items"
    __table_args__ = ({"schema": "pharmacy"},)

    gdn_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.goods_delivery_notes.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.batches.id", ondelete="RESTRICT"), nullable=False
    )
    qty_issued: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)

    gdn: Mapped["GoodsDeliveryNote"] = relationship(back_populates="items")


class DepartmentRequisition(LedgerRecordMixin, Base):
    __tablename__ = "department_requisitions"
    __table_args__ = ({"schema": "pharmacy"},)

    req_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    requesting_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    supplying_warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    items: Mapped[list["RequisitionItem"]] = relationship(
        back_populates="requisition", cascade="all, delete-orphan"
    )


class RequisitionItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "requisition_items"
    __table_args__ = ({"schema": "pharmacy"},)

    requisition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.department_requisitions.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    qty_requested: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    qty_approved: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False, default=Decimal("0"))

    requisition: Mapped["DepartmentRequisition"] = relationship(back_populates="items")


class StockTransfer(LedgerRecordMixin, Base):
    __tablename__ = "stock_transfers"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'in_transit', 'received', 'cancelled')",
            name="valid_transfer_status",
        ),
        {"schema": "pharmacy"},
    )

    transfer_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    from_warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    to_warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    items: Mapped[list["StockTransferItem"]] = relationship(
        back_populates="transfer", cascade="all, delete-orphan"
    )


class StockTransferItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stock_transfer_items"
    __table_args__ = ({"schema": "pharmacy"},)

    transfer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.stock_transfers.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    source_batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.batches.id", ondelete="RESTRICT"), nullable=False
    )
    qty: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)

    transfer: Mapped["StockTransfer"] = relationship(back_populates="items")


class StockReturn(LedgerRecordMixin, Base):
    __tablename__ = "stock_returns"
    __table_args__ = (
        CheckConstraint("return_type IN ('purchase_return', 'sales_return')", name="valid_ret_type"),
        {"schema": "pharmacy"},
    )

    return_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    return_type: Mapped[str] = mapped_column(String(24), nullable=False)
    warehouse_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.suppliers.id", ondelete="RESTRICT"), nullable=True
    )
    pos_sale_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.pos_sales.id", ondelete="RESTRICT"), nullable=True
    )
    total_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )

    items: Mapped[list["StockReturnItem"]] = relationship(
        back_populates="stock_return", cascade="all, delete-orphan"
    )


class StockReturnItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stock_return_items"
    __table_args__ = ({"schema": "pharmacy"},)

    return_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.stock_returns.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.batches.id", ondelete="RESTRICT"), nullable=False
    )
    qty: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    unit_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)

    stock_return: Mapped["StockReturn"] = relationship(back_populates="items")


class Stocktake(LedgerRecordMixin, Base):
    __tablename__ = "stocktakes"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'counted', 'posted')", name="valid_stocktake_status"),
        {"schema": "pharmacy"},
    )

    stocktake_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    warehouse_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    counted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )

    items: Mapped[list["StocktakeItem"]] = relationship(
        back_populates="stocktake", cascade="all, delete-orphan"
    )


class StocktakeItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stocktake_items"
    __table_args__ = ({"schema": "pharmacy"},)

    stocktake_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.stocktakes.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.batches.id", ondelete="RESTRICT"), nullable=False
    )
    system_qty: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    counted_qty: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    variance_qty: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)

    stocktake: Mapped["Stocktake"] = relationship(back_populates="items")


class PosCustomer(AuditedMasterMixin, Base):
    """Standalone Pharmacy credit customer."""

    __tablename__ = "pos_customers"
    __table_args__ = ({"schema": "pharmacy"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    credit_limit: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    current_balance: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    linked_patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.patients.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PosSale(LedgerRecordMixin, Base):
    """High-speed Pharmacy POS sale supporting FEFO batch deduction and credit billing."""

    __tablename__ = "pos_sales"
    __table_args__ = (
        CheckConstraint(
            "payment_type IN ('cash', 'card', 'credit', 'split')", name="valid_pos_pay"
        ),
        {"schema": "pharmacy"},
    )

    sale_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.pos_customers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.patients.id", ondelete="RESTRICT", use_alter=True),
        nullable=True,
    )
    prescription_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.prescriptions.id", ondelete="RESTRICT", use_alter=True),
        nullable=True,
    )
    cashier_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False
    )
    payment_type: Mapped[str] = mapped_column(String(20), nullable=False, default="cash")
    subtotal: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    tax_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    total_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    change_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    credit_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed")
    sold_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )

    items: Mapped[list["PosSaleItem"]] = relationship(
        back_populates="pos_sale", cascade="all, delete-orphan"
    )


class PosSaleItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pos_sale_items"
    __table_args__ = ({"schema": "pharmacy"},)

    pos_sale_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.pos_sales.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.batches.id", ondelete="RESTRICT"), nullable=False
    )
    qty: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    tax_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    line_total: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)

    pos_sale: Mapped["PosSale"] = relationship(back_populates="items")


class CustomerPayment(LedgerRecordMixin, Base):
    __tablename__ = "customer_payments"
    __table_args__ = ({"schema": "pharmacy"},)

    receipt_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.pos_customers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    cashbox_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.cashboxes.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )


class SupplierPayment(LedgerRecordMixin, Base):
    __tablename__ = "supplier_payments"
    __table_args__ = ({"schema": "pharmacy"},)

    voucher_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    grn_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.goods_receipt_notes.id", ondelete="RESTRICT"),
        nullable=True,
    )
    cashbox_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.cashboxes.id", ondelete="RESTRICT"), nullable=True
    )
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.bank_accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
