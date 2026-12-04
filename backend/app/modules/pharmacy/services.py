from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accountant.gl_engine import GlPostingService, JournalLineSpec
from app.modules.core.models import User
from app.modules.core.services import (
    AccessControlService,
    AuditService,
    DocumentSequenceService,
)
from app.modules.pharmacy.models import (
    Batch,
    DepartmentRequisition,
    DosageForm,
    GDNItem,
    GoodsDeliveryNote,
    GoodsReceiptNote,
    GRNItem,
    ItemCategory,
    PharmacyItem,
    PosCustomer,
    PosSale,
    PosSaleItem,
    PurchaseOrder,
    PurchaseOrderItem,
    RequisitionItem,
    StockLedger,
    StockReturn,
    StockReturnItem,
    Stocktake,
    StocktakeItem,
    StockTransfer,
    StockTransferItem,
    Supplier,
)
from app.modules.pharmacy.schemas import (
    DosageFormCreate,
    GDNCreate,
    GRNCreate,
    ItemCategoryCreate,
    PharmacyItemCreate,
    PosCustomerCreate,
    PosSaleCreate,
    PurchaseOrderCreate,
    RequisitionCreate,
    StockReturnCreate,
    StocktakeCreate,
    StockTransferCreate,
    SupplierCreate,
)
from app.shared.exceptions import (
    ConflictError,
    DomainValidationError,
    InsufficientStockError,
    NotFoundError,
)


class FefoAllocationService:
    """Strict First-Expired, First-Out (FEFO) batch selection & deduction engine."""

    @staticmethod
    async def allocate_and_deduct(
        session: AsyncSession,
        *,
        warehouse_location_id: uuid.UUID,
        item_id: uuid.UUID,
        qty_needed: Decimal,
        movement_type: str,
        ref_doc_type: str,
        ref_doc_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        allow_expired: bool = False,
    ) -> list[tuple[Batch, Decimal]]:
        today = date.today()
        stmt = (
            select(Batch)
            .where(
                Batch.warehouse_location_id == warehouse_location_id,
                Batch.item_id == item_id,
                Batch.is_blocked.is_(False),
                Batch.deleted_at.is_(None),
                (Batch.qty_on_hand - Batch.qty_reserved) > Decimal("0"),
            )
            .order_by(Batch.expiry_date.asc(), Batch.created_at.asc())
        )
        if not allow_expired:
            stmt = stmt.where(Batch.expiry_date >= today)

        batches = list((await session.execute(stmt)).scalars().all())
        total_avail = sum((b.qty_on_hand - b.qty_reserved for b in batches), Decimal("0"))
        if total_avail < qty_needed:
            raise InsufficientStockError(
                f"Insufficient non-expired stock for item '{item_id}' in location '{warehouse_location_id}': "
                f"needed={qty_needed}, available={total_avail}"
            )

        remaining = qty_needed
        allocations: list[tuple[Batch, Decimal]] = []
        for batch in batches:
            if remaining <= 0:
                break
            available = batch.qty_on_hand - batch.qty_reserved
            take = min(available, remaining)
            batch.qty_on_hand -= take
            batch.updated_by = actor_user_id
            remaining -= take
            allocations.append((batch, take))

            session.add(
                StockLedger(
                    warehouse_location_id=warehouse_location_id,
                    item_id=item_id,
                    batch_id=batch.id,
                    movement_type=movement_type,
                    ref_doc_type=ref_doc_type,
                    ref_doc_id=ref_doc_id,
                    qty_delta=-take,
                    unit_cost=batch.unit_cost,
                    balance_after=batch.qty_on_hand,
                    created_by=actor_user_id,
                    updated_by=actor_user_id,
                )
            )
        return allocations


class PharmacyService:
    """Comprehensive Pharmacy, Inventory, Procurement, Transfers, Stocktake & Standalone POS."""

    @staticmethod
    async def create_category(
        session: AsyncSession, *, payload: ItemCategoryCreate, actor_user_id: uuid.UUID
    ) -> ItemCategory:
        dup = (
            await session.execute(select(ItemCategory).where(ItemCategory.code == payload.code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Category '{payload.code}' already exists")
        cat = ItemCategory(**payload.model_dump(), created_by=actor_user_id, updated_by=actor_user_id)
        session.add(cat)
        await session.commit()
        await session.refresh(cat)
        return cat

    @staticmethod
    async def create_dosage_form(
        session: AsyncSession, *, payload: DosageFormCreate, actor_user_id: uuid.UUID
    ) -> DosageForm:
        dup = (
            await session.execute(select(DosageForm).where(DosageForm.code == payload.code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Dosage form '{payload.code}' already exists")
        df = DosageForm(**payload.model_dump(), created_by=actor_user_id, updated_by=actor_user_id)
        session.add(df)
        await session.commit()
        await session.refresh(df)
        return df

    @staticmethod
    async def create_item(
        session: AsyncSession, *, payload: PharmacyItemCreate, actor_user_id: uuid.UUID
    ) -> PharmacyItem:
        dup = (
            await session.execute(select(PharmacyItem).where(PharmacyItem.item_code == payload.item_code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Item code '{payload.item_code}' already exists")
        if payload.barcode:
            dup_bc = (
                await session.execute(select(PharmacyItem).where(PharmacyItem.barcode == payload.barcode))
            ).scalar_one_or_none()
            if dup_bc:
                raise ConflictError(f"Barcode '{payload.barcode}' already assigned to another item")

        item = PharmacyItem(**payload.model_dump(), created_by=actor_user_id, updated_by=actor_user_id)
        session.add(item)
        await session.commit()
        await session.refresh(item)
        return item

    @staticmethod
    async def create_supplier(
        session: AsyncSession, *, payload: SupplierCreate, actor_user_id: uuid.UUID
    ) -> Supplier:
        dup = (
            await session.execute(select(Supplier).where(Supplier.code == payload.code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Supplier code '{payload.code}' already exists")
        ap_acc_id = await GlPostingService.resolve_account_id(session, "AP_SUPPLIER")
        sup = Supplier(
            **payload.model_dump(),
            payable_account_id=ap_acc_id,
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        session.add(sup)
        await session.commit()
        await session.refresh(sup)
        return sup

    @staticmethod
    async def create_purchase_order(
        session: AsyncSession, *, payload: PurchaseOrderCreate, actor: User
    ) -> PurchaseOrder:
        await AccessControlService.require_location_access(
            session, user=actor, location_id=payload.warehouse_location_id, require_transact=True
        )
        po_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="PO"
        )
        total = sum((i.qty_ordered * i.unit_cost for i in payload.items), Decimal("0"))
        po = PurchaseOrder(
            po_no=po_no,
            branch_id=payload.branch_id,
            supplier_id=payload.supplier_id,
            warehouse_location_id=payload.warehouse_location_id,
            order_date=payload.order_date,
            expected_date=payload.expected_date,
            status="pending_approval",
            total_amount=total,
            notes=payload.notes,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(po)
        await session.flush()

        for line in payload.items:
            session.add(
                PurchaseOrderItem(
                    po_id=po.id,
                    item_id=line.item_id,
                    qty_ordered=line.qty_ordered,
                    unit_cost=line.unit_cost,
                    line_total=line.qty_ordered * line.unit_cost,
                )
            )
        await session.commit()
        await session.refresh(po)
        return po

    @staticmethod
    async def approve_purchase_order(
        session: AsyncSession, *, po_id: uuid.UUID, actor: User
    ) -> PurchaseOrder:
        po = (
            await session.execute(select(PurchaseOrder).where(PurchaseOrder.id == po_id))
        ).scalar_one_or_none()
        if po is None:
            raise NotFoundError("Purchase Order not found")
        if po.status not in ("draft", "pending_approval"):
            raise DomainValidationError(f"Cannot approve PO in status '{po.status}'")

        await AccessControlService.require_approval_authority(
            session,
            user=actor,
            workflow_code="po_approval",
            required_level=1,
            amount=po.total_amount,
        )
        po.status = "approved"
        po.updated_by = actor.id
        await AuditService.record(
            session,
            actor_user_id=actor.id,
            action="APPROVE_PO",
            schema_name="pharmacy",
            table_name="purchase_orders",
            record_id=po.id,
            new_values={"po_no": po.po_no, "total_amount": str(po.total_amount)},
        )
        await session.commit()
        await session.refresh(po)
        return po

    @staticmethod
    async def create_grn(
        session: AsyncSession, *, payload: GRNCreate, actor: User
    ) -> GoodsReceiptNote:
        """Receive stock into Batch/Lot & Expiry tracking and auto-post Inventory/AP GL."""
        await AccessControlService.require_location_access(
            session, user=actor, location_id=payload.warehouse_location_id, require_transact=True
        )
        grn_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="GRN"
        )
        grn = GoodsReceiptNote(
            grn_no=grn_no,
            branch_id=payload.branch_id,
            po_id=payload.po_id,
            supplier_id=payload.supplier_id,
            warehouse_location_id=payload.warehouse_location_id,
            supplier_invoice_no=payload.supplier_invoice_no,
            status="posted",
            total_cost=Decimal("0"),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(grn)
        await session.flush()

        total_cost = Decimal("0")
        for item_in in payload.items:
            total_qty = item_in.qty_received + item_in.bonus_qty
            line_cost = item_in.qty_received * item_in.unit_cost
            total_cost += line_cost

            batch = (
                await session.execute(
                    select(Batch).where(
                        Batch.item_id == item_in.item_id,
                        Batch.warehouse_location_id == payload.warehouse_location_id,
                        Batch.lot_number == item_in.lot_number,
                        Batch.expiry_date == item_in.expiry_date,
                    )
                )
            ).scalar_one_or_none()
            if batch is None:
                batch = Batch(
                    item_id=item_in.item_id,
                    warehouse_location_id=payload.warehouse_location_id,
                    lot_number=item_in.lot_number,
                    expiry_date=item_in.expiry_date,
                    unit_cost=item_in.unit_cost,
                    qty_on_hand=total_qty,
                    created_by=actor.id,
                    updated_by=actor.id,
                )
                session.add(batch)
                await session.flush()
            else:
                batch.qty_on_hand += total_qty
                batch.unit_cost = item_in.unit_cost
                batch.updated_by = actor.id

            session.add(
                GRNItem(
                    grn_id=grn.id,
                    item_id=item_in.item_id,
                    batch_id=batch.id,
                    lot_number=item_in.lot_number,
                    expiry_date=item_in.expiry_date,
                    qty_received=item_in.qty_received,
                    bonus_qty=item_in.bonus_qty,
                    unit_cost=item_in.unit_cost,
                    line_total=line_cost,
                )
            )
            session.add(
                StockLedger(
                    warehouse_location_id=payload.warehouse_location_id,
                    item_id=item_in.item_id,
                    batch_id=batch.id,
                    movement_type="grn",
                    ref_doc_type="GRN",
                    ref_doc_id=grn.id,
                    qty_delta=total_qty,
                    unit_cost=item_in.unit_cost,
                    balance_after=batch.qty_on_hand,
                    created_by=actor.id,
                    updated_by=actor.id,
                )
            )

        grn.total_cost = total_cost
        if payload.po_id:
            po = (
                await session.execute(select(PurchaseOrder).where(PurchaseOrder.id == payload.po_id))
            ).scalar_one_or_none()
            if po:
                po.status = "closed"

        if total_cost > 0:
            inv_acc = await GlPostingService.resolve_account_id(session, "INVENTORY_ASSET")
            sup = (
                await session.execute(select(Supplier).where(Supplier.id == payload.supplier_id))
            ).scalar_one()
            ap_acc = sup.payable_account_id or await GlPostingService.resolve_account_id(
                session, "AP_SUPPLIER"
            )
            cc_id = await GlPostingService.resolve_cost_center_id(
                session, payload.warehouse_location_id
            )
            je = await GlPostingService.post_journal(
                session,
                branch_id=payload.branch_id,
                entry_date=date.today(),
                source_module="pharmacy",
                source_doc_type="GRN",
                source_doc_id=grn.id,
                description=f"Goods Receipt {grn.grn_no}",
                lines=[
                    JournalLineSpec(
                        account_id=inv_acc,
                        debit=total_cost,
                        cost_center_id=cc_id,
                        memo=grn.grn_no,
                    ),
                    JournalLineSpec(
                        account_id=ap_acc,
                        credit=total_cost,
                        partner_type="supplier",
                        partner_id=sup.id,
                        memo=grn.grn_no,
                    ),
                ],
                actor_user_id=actor.id,
            )
            grn.journal_entry_id = je.id

        await session.commit()
        await session.refresh(grn)
        return grn

    @staticmethod
    async def create_gdn(
        session: AsyncSession,
        *,
        payload: GDNCreate,
        actor: User,
        movement_type: str = "gdn",
        commit: bool = True,
    ) -> GoodsDeliveryNote:
        """Issue stock via FEFO (used for wards, OT consumables, prescriptions) & post COGS GL."""
        await AccessControlService.require_location_access(
            session, user=actor, location_id=payload.warehouse_location_id, require_transact=True
        )
        gdn_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="GDN"
        )
        gdn = GoodsDeliveryNote(
            gdn_no=gdn_no,
            branch_id=payload.branch_id,
            warehouse_location_id=payload.warehouse_location_id,
            target_location_id=payload.target_location_id,
            patient_id=payload.patient_id,
            surgery_id=payload.surgery_id,
            prescription_id=payload.prescription_id,
            status="posted",
            total_cost=Decimal("0"),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(gdn)
        await session.flush()

        total_cost = Decimal("0")
        for line in payload.items:
            allocs = await FefoAllocationService.allocate_and_deduct(
                session,
                warehouse_location_id=payload.warehouse_location_id,
                item_id=line.item_id,
                qty_needed=line.qty,
                movement_type=movement_type,
                ref_doc_type="GDN",
                ref_doc_id=gdn.id,
                actor_user_id=actor.id,
            )
            for batch, take in allocs:
                line_cost = take * batch.unit_cost
                total_cost += line_cost
                session.add(
                    GDNItem(
                        gdn_id=gdn.id,
                        item_id=line.item_id,
                        batch_id=batch.id,
                        qty_issued=take,
                        unit_cost=batch.unit_cost,
                        line_total=line_cost,
                    )
                )

        gdn.total_cost = total_cost
        if total_cost > 0:
            cogs_acc = await GlPostingService.resolve_account_id(session, "PHARMACY_COGS")
            inv_acc = await GlPostingService.resolve_account_id(session, "INVENTORY_ASSET")
            target_cc = await GlPostingService.resolve_cost_center_id(
                session, payload.target_location_id or payload.warehouse_location_id
            )
            wh_cc = await GlPostingService.resolve_cost_center_id(
                session, payload.warehouse_location_id
            )
            je = await GlPostingService.post_journal(
                session,
                branch_id=payload.branch_id,
                entry_date=date.today(),
                source_module="pharmacy",
                source_doc_type="GDN",
                source_doc_id=gdn.id,
                description=f"Goods Delivery {gdn.gdn_no}",
                lines=[
                    JournalLineSpec(account_id=cogs_acc, debit=total_cost, cost_center_id=target_cc),
                    JournalLineSpec(account_id=inv_acc, credit=total_cost, cost_center_id=wh_cc),
                ],
                actor_user_id=actor.id,
            )
            gdn.journal_entry_id = je.id

        if commit:
            await session.commit()
            await session.refresh(gdn)
        return gdn

    @staticmethod
    async def create_stock_transfer(
        session: AsyncSession, *, payload: StockTransferCreate, actor: User
    ) -> StockTransfer:
        """Inter-warehouse/pharmacy FEFO stock transfer preserving lot & expiry."""
        await AccessControlService.require_location_access(
            session, user=actor, location_id=payload.from_warehouse_id, require_transact=True
        )
        if payload.from_warehouse_id == payload.to_warehouse_id:
            raise DomainValidationError("Source and destination warehouses must be different")

        trf_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="TRANSFER"
        )
        trf = StockTransfer(
            transfer_no=trf_no,
            from_warehouse_id=payload.from_warehouse_id,
            to_warehouse_id=payload.to_warehouse_id,
            status="received",
            notes=payload.notes,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(trf)
        await session.flush()

        for line in payload.items:
            allocs = await FefoAllocationService.allocate_and_deduct(
                session,
                warehouse_location_id=payload.from_warehouse_id,
                item_id=line.item_id,
                qty_needed=line.qty,
                movement_type="transfer_out",
                ref_doc_type="TRANSFER",
                ref_doc_id=trf.id,
                actor_user_id=actor.id,
            )
            for src_batch, take in allocs:
                session.add(
                    StockTransferItem(
                        transfer_id=trf.id,
                        item_id=line.item_id,
                        source_batch_id=src_batch.id,
                        qty=take,
                    )
                )
                dest_batch = (
                    await session.execute(
                        select(Batch).where(
                            Batch.item_id == line.item_id,
                            Batch.warehouse_location_id == payload.to_warehouse_id,
                            Batch.lot_number == src_batch.lot_number,
                            Batch.expiry_date == src_batch.expiry_date,
                        )
                    )
                ).scalar_one_or_none()
                if dest_batch is None:
                    dest_batch = Batch(
                        item_id=line.item_id,
                        warehouse_location_id=payload.to_warehouse_id,
                        lot_number=src_batch.lot_number,
                        expiry_date=src_batch.expiry_date,
                        unit_cost=src_batch.unit_cost,
                        qty_on_hand=take,
                        created_by=actor.id,
                        updated_by=actor.id,
                    )
                    session.add(dest_batch)
                    await session.flush()
                else:
                    dest_batch.qty_on_hand += take
                    dest_batch.updated_by = actor.id

                session.add(
                    StockLedger(
                        warehouse_location_id=payload.to_warehouse_id,
                        item_id=line.item_id,
                        batch_id=dest_batch.id,
                        movement_type="transfer_in",
                        ref_doc_type="TRANSFER",
                        ref_doc_id=trf.id,
                        qty_delta=take,
                        unit_cost=src_batch.unit_cost,
                        balance_after=dest_batch.qty_on_hand,
                        created_by=actor.id,
                        updated_by=actor.id,
                    )
                )

        await session.commit()
        await session.refresh(trf)
        return trf

    @staticmethod
    async def create_requisition(
        session: AsyncSession, *, payload: RequisitionCreate, branch_id: uuid.UUID, actor: User
    ) -> DepartmentRequisition:
        req_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=branch_id, doc_type="REQ"
        )
        req = DepartmentRequisition(
            req_no=req_no,
            requesting_location_id=payload.requesting_location_id,
            supplying_warehouse_id=payload.supplying_warehouse_id,
            status="pending",
            notes=payload.notes,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(req)
        await session.flush()
        for item in payload.items:
            session.add(
                RequisitionItem(
                    requisition_id=req.id,
                    item_id=item.item_id,
                    qty_requested=item.qty_requested,
                )
            )
        await session.commit()
        await session.refresh(req)
        return req

    @staticmethod
    async def create_stocktake_and_post(
        session: AsyncSession, *, payload: StocktakeCreate, actor: User
    ) -> Stocktake:
        await AccessControlService.require_location_access(
            session, user=actor, location_id=payload.warehouse_location_id, require_transact=True
        )
        stk_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="STOCKTAKE"
        )
        stk = Stocktake(
            stocktake_no=stk_no,
            warehouse_location_id=payload.warehouse_location_id,
            status="posted",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(stk)
        await session.flush()

        net_value_delta = Decimal("0")
        for c in payload.counts:
            batch = (
                await session.execute(
                    select(Batch).where(
                        Batch.id == c.batch_id,
                        Batch.warehouse_location_id == payload.warehouse_location_id,
                    )
                )
            ).scalar_one_or_none()
            if batch is None:
                raise NotFoundError(f"Batch '{c.batch_id}' not found in warehouse")

            variance = c.counted_qty - batch.qty_on_hand
            session.add(
                StocktakeItem(
                    stocktake_id=stk.id,
                    item_id=batch.item_id,
                    batch_id=batch.id,
                    system_qty=batch.qty_on_hand,
                    counted_qty=c.counted_qty,
                    variance_qty=variance,
                )
            )
            if variance != 0:
                batch.qty_on_hand = c.counted_qty
                batch.updated_by = actor.id
                net_value_delta += variance * batch.unit_cost
                session.add(
                    StockLedger(
                        warehouse_location_id=payload.warehouse_location_id,
                        item_id=batch.item_id,
                        batch_id=batch.id,
                        movement_type="adjustment",
                        ref_doc_type="STOCKTAKE",
                        ref_doc_id=stk.id,
                        qty_delta=variance,
                        unit_cost=batch.unit_cost,
                        balance_after=batch.qty_on_hand,
                        created_by=actor.id,
                        updated_by=actor.id,
                    )
                )

        if net_value_delta != 0:
            inv_acc = await GlPostingService.resolve_account_id(session, "INVENTORY_ASSET")
            adj_acc = await GlPostingService.resolve_account_id(session, "INVENTORY_ADJUSTMENT")
            cc_id = await GlPostingService.resolve_cost_center_id(
                session, payload.warehouse_location_id
            )
            amt = abs(net_value_delta)
            lines = (
                [
                    JournalLineSpec(account_id=inv_acc, debit=amt, cost_center_id=cc_id),
                    JournalLineSpec(account_id=adj_acc, credit=amt, cost_center_id=cc_id),
                ]
                if net_value_delta > 0
                else [
                    JournalLineSpec(account_id=adj_acc, debit=amt, cost_center_id=cc_id),
                    JournalLineSpec(account_id=inv_acc, credit=amt, cost_center_id=cc_id),
                ]
            )
            je = await GlPostingService.post_journal(
                session,
                branch_id=payload.branch_id,
                entry_date=date.today(),
                source_module="pharmacy",
                source_doc_type="STOCKTAKE",
                source_doc_id=stk.id,
                description=f"Physical Stocktake Variance {stk.stocktake_no}",
                lines=lines,
                actor_user_id=actor.id,
            )
            stk.journal_entry_id = je.id

        await session.commit()
        await session.refresh(stk)
        return stk

    @staticmethod
    async def create_stock_return(
        session: AsyncSession, *, payload: StockReturnCreate, actor: User
    ) -> StockReturn:
        await AccessControlService.require_location_access(
            session, user=actor, location_id=payload.warehouse_location_id, require_transact=True
        )
        ret_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="RETURN"
        )
        ret = StockReturn(
            return_no=ret_no,
            return_type=payload.return_type,
            warehouse_location_id=payload.warehouse_location_id,
            supplier_id=payload.supplier_id,
            pos_sale_id=payload.pos_sale_id,
            reason=payload.reason,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(ret)
        await session.flush()

        total_amount = Decimal("0")
        for line in payload.items:
            batch = (
                await session.execute(select(Batch).where(Batch.id == line.batch_id))
            ).scalar_one()
            delta = -line.qty if payload.return_type == "purchase_return" else line.qty
            if batch.qty_on_hand + delta < 0:
                raise InsufficientStockError("Insufficient batch quantity for purchase return")
            batch.qty_on_hand += delta
            line_tot = line.qty * line.unit_amount
            total_amount += line_tot
            session.add(
                StockReturnItem(
                    return_id=ret.id,
                    item_id=line.item_id,
                    batch_id=batch.id,
                    qty=line.qty,
                    unit_amount=line.unit_amount,
                    line_total=line_tot,
                )
            )
            session.add(
                StockLedger(
                    warehouse_location_id=payload.warehouse_location_id,
                    item_id=line.item_id,
                    batch_id=batch.id,
                    movement_type=payload.return_type,
                    ref_doc_type="RETURN",
                    ref_doc_id=ret.id,
                    qty_delta=delta,
                    unit_cost=batch.unit_cost,
                    balance_after=batch.qty_on_hand,
                    created_by=actor.id,
                    updated_by=actor.id,
                )
            )

        ret.total_amount = total_amount
        await session.commit()
        await session.refresh(ret)
        return ret

    @staticmethod
    async def create_pos_customer(
        session: AsyncSession, *, payload: PosCustomerCreate, actor_user_id: uuid.UUID
    ) -> PosCustomer:
        dup = (
            await session.execute(select(PosCustomer).where(PosCustomer.code == payload.code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Customer code '{payload.code}' already exists")
        cust = PosCustomer(**payload.model_dump(), created_by=actor_user_id, updated_by=actor_user_id)
        session.add(cust)
        await session.commit()
        await session.refresh(cust)
        return cust

    @staticmethod
    async def create_pos_sale(
        session: AsyncSession, *, payload: PosSaleCreate, actor: User
    ) -> tuple[PosSale, dict[str, Any]]:
        """Execute high-speed Pharmacy POS sale with FEFO deduction, customer credit, and GL posting."""
        await AccessControlService.require_location_access(
            session, user=actor, location_id=payload.pharmacy_location_id, require_transact=True
        )
        sale_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="POS_SALE"
        )
        sale = PosSale(
            sale_no=sale_no,
            branch_id=payload.branch_id,
            pharmacy_location_id=payload.pharmacy_location_id,
            customer_id=payload.customer_id,
            patient_id=payload.patient_id,
            prescription_id=payload.prescription_id,
            cashier_user_id=actor.id,
            payment_type=payload.payment_type,
            subtotal=Decimal("0"),
            discount_amount=payload.discount_amount,
            tax_amount=Decimal("0"),
            total_amount=Decimal("0"),
            paid_amount=payload.paid_amount,
            change_amount=Decimal("0"),
            credit_amount=Decimal("0"),
            status="completed",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(sale)
        await session.flush()

        subtotal = Decimal("0")
        tax_total = Decimal("0")
        cogs_total = Decimal("0")
        receipt_lines: list[dict[str, Any]] = []

        for item_in in payload.items:
            item = (
                await session.execute(select(PharmacyItem).where(PharmacyItem.id == item_in.item_id))
            ).scalar_one_or_none()
            if item is None:
                raise NotFoundError(f"Pharmacy item '{item_in.item_id}' not found")

            allocs = await FefoAllocationService.allocate_and_deduct(
                session,
                warehouse_location_id=payload.pharmacy_location_id,
                item_id=item.id,
                qty_needed=item_in.qty,
                movement_type="pos_sale",
                ref_doc_type="POS_SALE",
                ref_doc_id=sale.id,
                actor_user_id=actor.id,
            )
            remaining_disc = item_in.discount_amount
            for idx, (batch, take) in enumerate(allocs):
                line_gross = (take * item.sale_price).quantize(Decimal("0.01"))
                disc = remaining_disc if idx == 0 else Decimal("0")
                net_before_tax = max(Decimal("0"), line_gross - disc)
                line_tax = (net_before_tax * item.tax_rate / Decimal("100")).quantize(
                    Decimal("0.01")
                )
                line_total = net_before_tax + line_tax
                subtotal += line_gross
                tax_total += line_tax
                cogs_total += (take * batch.unit_cost).quantize(Decimal("0.01"))

                session.add(
                    PosSaleItem(
                        pos_sale_id=sale.id,
                        item_id=item.id,
                        batch_id=batch.id,
                        qty=take,
                        unit_price=item.sale_price,
                        discount_amount=disc,
                        tax_amount=line_tax,
                        line_total=line_total,
                    )
                )
                receipt_lines.append(
                    {
                        "item_code": item.item_code,
                        "trade_name_en": item.trade_name_en,
                        "trade_name_ar": item.trade_name_ar,
                        "lot_number": batch.lot_number,
                        "expiry_date": str(batch.expiry_date),
                        "qty": str(take),
                        "unit_price": str(item.sale_price),
                        "line_total": str(line_total),
                    }
                )

        item_discounts = sum((i.discount_amount for i in payload.items), Decimal("0"))
        total_discount = item_discounts + payload.discount_amount
        grand_total = max(Decimal("0"), subtotal - total_discount + tax_total)

        if payload.payment_type in ("credit", "split"):
            if payload.customer_id is None:
                raise DomainValidationError("Customer ID is required for credit or split sales")
            customer = (
                await session.execute(
                    select(PosCustomer).where(PosCustomer.id == payload.customer_id)
                )
            ).scalar_one_or_none()
            if customer is None:
                raise NotFoundError("POS customer not found")

            credit_amt = max(Decimal("0"), grand_total - payload.paid_amount)
            if customer.current_balance + credit_amt > customer.credit_limit:
                raise DomainValidationError(
                    f"Customer credit limit exceeded: balance={customer.current_balance}, "
                    f"new_credit={credit_amt}, limit={customer.credit_limit}"
                )
            customer.current_balance += credit_amt
            cash_collected = min(grand_total, payload.paid_amount)
            change_amt = max(Decimal("0"), payload.paid_amount - grand_total)
        else:
            if payload.paid_amount < grand_total:
                raise DomainValidationError(
                    f"Paid amount ({payload.paid_amount}) is less than total ({grand_total})"
                )
            credit_amt = Decimal("0")
            cash_collected = grand_total
            change_amt = payload.paid_amount - grand_total

        sale.subtotal = subtotal
        sale.discount_amount = total_discount
        sale.tax_amount = tax_total
        sale.total_amount = grand_total
        sale.change_amount = change_amt
        sale.credit_amount = credit_amt

        # Auto-post double-entry Revenue + Tax + COGS Journal Entry
        cc_id = await GlPostingService.resolve_cost_center_id(session, payload.pharmacy_location_id)
        rev_acc = await GlPostingService.resolve_account_id(session, "PHARMACY_SALES_REVENUE")
        cash_acc = await GlPostingService.resolve_account_id(session, "CASH_DEFAULT")
        ar_acc = await GlPostingService.resolve_account_id(session, "AR_POS_CUSTOMER")
        tax_acc = await GlPostingService.resolve_account_id(session, "TAX_PAYABLE")
        cogs_acc = await GlPostingService.resolve_account_id(session, "PHARMACY_COGS")
        inv_acc = await GlPostingService.resolve_account_id(session, "INVENTORY_ASSET")

        je_lines: list[JournalLineSpec] = []
        if cash_collected > 0:
            je_lines.append(
                JournalLineSpec(account_id=cash_acc, debit=cash_collected, cost_center_id=cc_id)
            )
        if credit_amt > 0:
            je_lines.append(
                JournalLineSpec(
                    account_id=ar_acc,
                    debit=credit_amt,
                    cost_center_id=cc_id,
                    partner_type="pos_customer",
                    partner_id=payload.customer_id,
                )
            )
        net_sales = grand_total - tax_total
        if net_sales > 0:
            je_lines.append(
                JournalLineSpec(account_id=rev_acc, credit=net_sales, cost_center_id=cc_id)
            )
        if tax_total > 0:
            je_lines.append(
                JournalLineSpec(account_id=tax_acc, credit=tax_total, cost_center_id=cc_id)
            )
        if cogs_total > 0:
            je_lines.append(
                JournalLineSpec(account_id=cogs_acc, debit=cogs_total, cost_center_id=cc_id)
            )
            je_lines.append(
                JournalLineSpec(account_id=inv_acc, credit=cogs_total, cost_center_id=cc_id)
            )

        if je_lines:
            je = await GlPostingService.post_journal(
                session,
                branch_id=payload.branch_id,
                entry_date=date.today(),
                source_module="pharmacy",
                source_doc_type="POS_SALE",
                source_doc_id=sale.id,
                description=f"Pharmacy POS Sale {sale.sale_no}",
                lines=je_lines,
                actor_user_id=actor.id,
            )
            sale.journal_entry_id = je.id

        await session.commit()
        await session.refresh(sale)
        return sale, {
            "sale_no": sale.sale_no,
            "sold_at": sale.sold_at.isoformat(),
            "lines": receipt_lines,
            "subtotal": str(sale.subtotal),
            "discount_amount": str(sale.discount_amount),
            "tax_amount": str(sale.tax_amount),
            "total_amount": str(sale.total_amount),
            "paid_amount": str(sale.paid_amount),
            "change_amount": str(sale.change_amount),
            "credit_amount": str(sale.credit_amount),
        }

    @staticmethod
    async def list_expiring_batches(
        session: AsyncSession, *, days_ahead: int = 90, warehouse_location_id: uuid.UUID | None = None
    ) -> list[Batch]:
        cutoff = date.today() + timedelta(days=days_ahead)
        stmt = select(Batch).where(
            Batch.expiry_date <= cutoff,
            Batch.qty_on_hand > Decimal("0"),
            Batch.deleted_at.is_(None),
        )
        if warehouse_location_id:
            stmt = stmt.where(Batch.warehouse_location_id == warehouse_location_id)
        return list((await session.execute(stmt.order_by(Batch.expiry_date.asc()))).scalars().all())
