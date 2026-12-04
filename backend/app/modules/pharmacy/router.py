from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core_infra.database import get_db_session
from app.modules.core.dependencies import require_app_mode, require_permissions
from app.modules.core.models import User
from app.modules.pharmacy.models import (
    Batch,
    ItemCategory,
    PharmacyItem,
    PosCustomer,
    Supplier,
)
from app.modules.pharmacy.schemas import (
    BatchOut,
    DosageFormCreate,
    DosageFormOut,
    GDNCreate,
    GDNOut,
    GRNCreate,
    GRNOut,
    ItemCategoryCreate,
    ItemCategoryOut,
    PharmacyItemCreate,
    PharmacyItemOut,
    PosCustomerCreate,
    PosCustomerOut,
    PosSaleCreate,
    PosSaleOut,
    PurchaseOrderCreate,
    PurchaseOrderOut,
    StockReturnCreate,
    StocktakeCreate,
    StockTransferCreate,
    StockTransferOut,
    SupplierCreate,
    SupplierOut,
)
from app.modules.pharmacy.services import PharmacyService

pharmacy_router = APIRouter(
    prefix="/pharmacy",
    tags=["Pharmacy & Inventory (Saitech Pharmacy)"],
    dependencies=[Depends(require_app_mode("his", "pharmacy"))],
)


@pharmacy_router.get(
    "/categories",
    response_model=list[ItemCategoryOut],
    dependencies=[Depends(require_permissions("pharmacy.item.read"))],
)
async def list_categories(session: AsyncSession = Depends(get_db_session)) -> list[ItemCategoryOut]:
    rows = (await session.execute(select(ItemCategory).order_by(ItemCategory.code))).scalars().all()
    return [ItemCategoryOut.model_validate(r) for r in rows]


@pharmacy_router.post("/categories", response_model=ItemCategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: ItemCategoryCreate,
    current_user: User = Depends(require_permissions("pharmacy.item.write")),
    session: AsyncSession = Depends(get_db_session),
) -> ItemCategoryOut:
    row = await PharmacyService.create_category(
        session, payload=payload, actor_user_id=current_user.id
    )
    return ItemCategoryOut.model_validate(row)


@pharmacy_router.post("/dosage-forms", response_model=DosageFormOut, status_code=status.HTTP_201_CREATED)
async def create_dosage_form(
    payload: DosageFormCreate,
    current_user: User = Depends(require_permissions("pharmacy.item.write")),
    session: AsyncSession = Depends(get_db_session),
) -> DosageFormOut:
    row = await PharmacyService.create_dosage_form(
        session, payload=payload, actor_user_id=current_user.id
    )
    return DosageFormOut.model_validate(row)


@pharmacy_router.get(
    "/items",
    response_model=list[PharmacyItemOut],
    dependencies=[Depends(require_permissions("pharmacy.item.read"))],
)
async def list_items(
    q: str | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[PharmacyItemOut]:
    stmt = select(PharmacyItem).where(PharmacyItem.deleted_at.is_(None))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            PharmacyItem.trade_name_en.ilike(like)
            | PharmacyItem.trade_name_ar.ilike(like)
            | PharmacyItem.scientific_name.ilike(like)
            | PharmacyItem.barcode.ilike(like)
            | PharmacyItem.item_code.ilike(like)
        )
    rows = (await session.execute(stmt.order_by(PharmacyItem.trade_name_en))).scalars().all()
    return [PharmacyItemOut.model_validate(r) for r in rows]


@pharmacy_router.post("/items", response_model=PharmacyItemOut, status_code=status.HTTP_201_CREATED)
async def create_item(
    payload: PharmacyItemCreate,
    current_user: User = Depends(require_permissions("pharmacy.item.write")),
    session: AsyncSession = Depends(get_db_session),
) -> PharmacyItemOut:
    row = await PharmacyService.create_item(session, payload=payload, actor_user_id=current_user.id)
    return PharmacyItemOut.model_validate(row)


@pharmacy_router.get(
    "/batches",
    response_model=list[BatchOut],
    dependencies=[Depends(require_permissions("pharmacy.item.read"))],
)
async def list_batches(
    warehouse_location_id: uuid.UUID | None = None,
    item_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[BatchOut]:
    stmt = select(Batch).where(Batch.deleted_at.is_(None))
    if warehouse_location_id:
        stmt = stmt.where(Batch.warehouse_location_id == warehouse_location_id)
    if item_id:
        stmt = stmt.where(Batch.item_id == item_id)
    rows = (await session.execute(stmt.order_by(Batch.expiry_date.asc()))).scalars().all()
    return [BatchOut.model_validate(r) for r in rows]


@pharmacy_router.get(
    "/alerts/expiring",
    response_model=list[BatchOut],
    dependencies=[Depends(require_permissions("pharmacy.item.read"))],
)
async def expiring_alerts(
    days_ahead: int = Query(default=90, ge=1, le=730),
    warehouse_location_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[BatchOut]:
    rows = await PharmacyService.list_expiring_batches(
        session, days_ahead=days_ahead, warehouse_location_id=warehouse_location_id
    )
    return [BatchOut.model_validate(r) for r in rows]


@pharmacy_router.get(
    "/suppliers",
    response_model=list[SupplierOut],
    dependencies=[Depends(require_permissions("pharmacy.item.read"))],
)
async def list_suppliers(session: AsyncSession = Depends(get_db_session)) -> list[SupplierOut]:
    rows = (await session.execute(select(Supplier).order_by(Supplier.code))).scalars().all()
    return [SupplierOut.model_validate(r) for r in rows]


@pharmacy_router.post("/suppliers", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
async def create_supplier(
    payload: SupplierCreate,
    current_user: User = Depends(require_permissions("pharmacy.procurement.write")),
    session: AsyncSession = Depends(get_db_session),
) -> SupplierOut:
    row = await PharmacyService.create_supplier(
        session, payload=payload, actor_user_id=current_user.id
    )
    return SupplierOut.model_validate(row)


@pharmacy_router.post("/purchase-orders", response_model=PurchaseOrderOut, status_code=status.HTTP_201_CREATED)
async def create_po(
    payload: PurchaseOrderCreate,
    current_user: User = Depends(require_permissions("pharmacy.procurement.write")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseOrderOut:
    po = await PharmacyService.create_purchase_order(session, payload=payload, actor=current_user)
    return PurchaseOrderOut.model_validate(po)


@pharmacy_router.post("/purchase-orders/{po_id}/approve", response_model=PurchaseOrderOut)
async def approve_po(
    po_id: uuid.UUID,
    current_user: User = Depends(require_permissions("pharmacy.procurement.write")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseOrderOut:
    po = await PharmacyService.approve_purchase_order(session, po_id=po_id, actor=current_user)
    return PurchaseOrderOut.model_validate(po)


@pharmacy_router.post("/grns", response_model=GRNOut, status_code=status.HTTP_201_CREATED)
async def create_grn(
    payload: GRNCreate,
    current_user: User = Depends(require_permissions("pharmacy.procurement.write")),
    session: AsyncSession = Depends(get_db_session),
) -> GRNOut:
    grn = await PharmacyService.create_grn(session, payload=payload, actor=current_user)
    return GRNOut.model_validate(grn)


@pharmacy_router.post("/gdns", response_model=GDNOut, status_code=status.HTTP_201_CREATED)
async def create_gdn(
    payload: GDNCreate,
    current_user: User = Depends(require_permissions("pharmacy.transfer.write")),
    session: AsyncSession = Depends(get_db_session),
) -> GDNOut:
    gdn = await PharmacyService.create_gdn(session, payload=payload, actor=current_user)
    return GDNOut.model_validate(gdn)


@pharmacy_router.post("/transfers", response_model=StockTransferOut, status_code=status.HTTP_201_CREATED)
async def create_transfer(
    payload: StockTransferCreate,
    current_user: User = Depends(require_permissions("pharmacy.transfer.write")),
    session: AsyncSession = Depends(get_db_session),
) -> StockTransferOut:
    trf = await PharmacyService.create_stock_transfer(session, payload=payload, actor=current_user)
    return StockTransferOut.model_validate(trf)


@pharmacy_router.post("/returns", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_return(
    payload: StockReturnCreate,
    current_user: User = Depends(require_permissions("pharmacy.transfer.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    ret = await PharmacyService.create_stock_return(session, payload=payload, actor=current_user)
    return {"id": str(ret.id), "return_no": ret.return_no}


@pharmacy_router.post("/stocktakes", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_stocktake(
    payload: StocktakeCreate,
    current_user: User = Depends(require_permissions("pharmacy.transfer.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    stk = await PharmacyService.create_stocktake_and_post(
        session, payload=payload, actor=current_user
    )
    return {"id": str(stk.id), "stocktake_no": stk.stocktake_no}


@pharmacy_router.get(
    "/pos/customers",
    response_model=list[PosCustomerOut],
    dependencies=[Depends(require_permissions("pharmacy.pos.sell"))],
)
async def list_pos_customers(session: AsyncSession = Depends(get_db_session)) -> list[PosCustomerOut]:
    rows = (await session.execute(select(PosCustomer).order_by(PosCustomer.name))).scalars().all()
    return [PosCustomerOut.model_validate(r) for r in rows]


@pharmacy_router.post("/pos/customers", response_model=PosCustomerOut, status_code=status.HTTP_201_CREATED)
async def create_pos_customer(
    payload: PosCustomerCreate,
    current_user: User = Depends(require_permissions("pharmacy.pos.sell")),
    session: AsyncSession = Depends(get_db_session),
) -> PosCustomerOut:
    row = await PharmacyService.create_pos_customer(
        session, payload=payload, actor_user_id=current_user.id
    )
    return PosCustomerOut.model_validate(row)


@pharmacy_router.post("/pos/sales", response_model=dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_pos_sale(
    payload: PosSaleCreate,
    current_user: User = Depends(require_permissions("pharmacy.pos.sell")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    sale, receipt = await PharmacyService.create_pos_sale(
        session, payload=payload, actor=current_user
    )
    return {"sale": PosSaleOut.model_validate(sale), "receipt_80mm": receipt}
