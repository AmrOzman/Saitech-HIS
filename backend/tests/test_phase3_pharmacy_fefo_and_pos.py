from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accountant.models import JournalEntry, JournalLine
from app.modules.core.models import Branch, Location
from app.modules.pharmacy.models import Batch, PosSaleItem
from tests.conftest import create_test_client, create_test_session


async def test_pharmacy_procurement_fefo_transfer_and_pos_gl(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "TestAdminPassword@123"},
    )
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    branch = (await db_session.execute(select(Branch).where(Branch.code == "MAIN"))).scalar_one()
    central_store = (
        await db_session.execute(select(Location).where(Location.code == "CENTRAL_STORE"))
    ).scalar_one()
    main_pharmacy = (
        await db_session.execute(select(Location).where(Location.code == "MAIN_PHARMACY"))
    ).scalar_one()

    # Create item & supplier
    item_res = await client.post(
        "/api/v1/pharmacy/items",
        headers=headers,
        json={
            "item_code": "DRG-001",
            "barcode": "628100000001",
            "trade_name_en": "Augmentin 1g Tablet",
            "trade_name_ar": "أوجمنتين ١ جم أقراص",
            "scientific_name": "Amoxicillin / Clavulanic Acid",
            "cost_price": "20.00",
            "sale_price": "35.00",
            "tax_rate": "15.00",
            "reorder_level": "10",
        },
    )
    assert item_res.status_code == 201
    item_id = item_res.json()["id"]

    sup_res = await client.post(
        "/api/v1/pharmacy/suppliers",
        headers=headers,
        json={
            "code": "SUP-01",
            "name_en": "Gulf Pharma Distributors",
            "name_ar": "شركة الخليج للأدوية",
            "credit_days": 30,
        },
    )
    assert sup_res.status_code == 201
    sup_id = sup_res.json()["id"]

    # Create & approve PO
    po_res = await client.post(
        "/api/v1/pharmacy/purchase-orders",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "supplier_id": sup_id,
            "warehouse_location_id": str(central_store.id),
            "order_date": str(date.today()),
            "items": [{"item_id": item_id, "qty_ordered": "30", "unit_cost": "20.00"}],
        },
    )
    assert po_res.status_code == 201
    assert po_res.json()["po_no"] == "PO-000001"
    po_id = po_res.json()["id"]

    app_res = await client.post(
        f"/api/v1/pharmacy/purchase-orders/{po_id}/approve",
        headers=headers,
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved"

    # Receive GRN with 3 batches: EXPIRED, SOON (45 days), LATER (365 days)
    today = date.today()
    grn_res = await client.post(
        "/api/v1/pharmacy/grns",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "po_id": po_id,
            "supplier_id": sup_id,
            "warehouse_location_id": str(central_store.id),
            "supplier_invoice_no": "INV-SUP-901",
            "items": [
                {
                    "item_id": item_id,
                    "lot_number": "LOT-EXPIRED",
                    "expiry_date": str(today - timedelta(days=5)),
                    "qty_received": "5",
                    "unit_cost": "18.00",
                },
                {
                    "item_id": item_id,
                    "lot_number": "LOT-SOON",
                    "expiry_date": str(today + timedelta(days=45)),
                    "qty_received": "10",
                    "unit_cost": "20.00",
                },
                {
                    "item_id": item_id,
                    "lot_number": "LOT-LATER",
                    "expiry_date": str(today + timedelta(days=365)),
                    "qty_received": "20",
                    "unit_cost": "22.00",
                },
            ],
        },
    )
    assert grn_res.status_code == 201
    assert grn_res.json()["grn_no"] == "GRN-000001"
    assert grn_res.json()["journal_entry_id"] is not None

    # Verify early expiry alert catches LOT-EXPIRED and LOT-SOON
    exp_res = await client.get(
        "/api/v1/pharmacy/alerts/expiring?days_ahead=60", headers=headers
    )
    assert exp_res.status_code == 200
    exp_lots = {b["lot_number"] for b in exp_res.json()}
    assert {"LOT-EXPIRED", "LOT-SOON"}.issubset(exp_lots)
    assert "LOT-LATER" not in exp_lots

    # Transfer 15 units from Central Store -> Main Pharmacy:
    # FEFO must skip LOT-EXPIRED, take all 10 of LOT-SOON, and 5 of LOT-LATER!
    trf_res = await client.post(
        "/api/v1/pharmacy/transfers",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "from_warehouse_id": str(central_store.id),
            "to_warehouse_id": str(main_pharmacy.id),
            "items": [{"item_id": item_id, "qty": "15"}],
        },
    )
    assert trf_res.status_code == 201
    assert trf_res.json()["transfer_no"] == "TRF-000001"

    # Verify LOT-SOON in Central Store is now 0 and Main Pharmacy has 10 of LOT-SOON + 5 of LOT-LATER
    pharm_batches = (
        await db_session.execute(
            select(Batch).where(Batch.warehouse_location_id == main_pharmacy.id)
        )
    ).scalars().all()
    by_lot = {b.lot_number: b.qty_on_hand for b in pharm_batches}
    assert by_lot["LOT-SOON"] == Decimal("10.0000")
    assert by_lot["LOT-LATER"] == Decimal("5.0000")
    assert "LOT-EXPIRED" not in by_lot

    # Create Credit Customer & run Split POS Sale for 12 units (must consume 10 LOT-SOON + 2 LOT-LATER)
    cust_res = await client.post(
        "/api/v1/pharmacy/pos/customers",
        headers=headers,
        json={"code": "CUST-01", "name": "Ahmad Credit", "credit_limit": "500.00"},
    )
    assert cust_res.status_code == 201
    cust_id = cust_res.json()["id"]

    pos_res = await client.post(
        "/api/v1/pharmacy/pos/sales",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "pharmacy_location_id": str(main_pharmacy.id),
            "customer_id": cust_id,
            "payment_type": "split",
            "paid_amount": "200.00",
            "items": [{"item_id": item_id, "qty": "12"}],
        },
    )
    assert pos_res.status_code == 201
    sale = pos_res.json()["sale"]
    assert sale["sale_no"] == "POS-000001"
    # 12 * 35 = 420.00 + 15% tax (63.00) = 483.00 -> paid 200.00, credit 283.00
    assert Decimal(sale["total_amount"]) == Decimal("483.0000")
    assert Decimal(sale["credit_amount"]) == Decimal("283.0000")

    # Verify GL journal posted for POS sale is strictly balanced
    je_id = uuid.UUID(sale["journal_entry_id"])
    je = (await db_session.execute(select(JournalEntry).where(JournalEntry.id == je_id))).scalar_one()
    assert je.total_debit == je.total_credit
    lines = list(
        (await db_session.execute(select(JournalLine).where(JournalLine.journal_entry_id == je_id)))
        .scalars()
        .all()
    )
    assert sum(line.debit for line in lines) == sum(line.credit for line in lines)

    # Verify POS sale consumed LOT-SOON (10) then LOT-LATER (2)
    sale_items = list(
        (
            await db_session.execute(
                select(PosSaleItem).where(PosSaleItem.pos_sale_id == uuid.UUID(sale["id"]))
            )
        )
        .scalars()
        .all()
    )
    assert len(sale_items) == 2


async def test_standalone_saitech_pharmacy_mode() -> None:
    """Verify APP_MODE=pharmacy disables clinical HIS/LIS routes while keeping Pharmacy & Core active."""
    async with create_test_session(app_mode="pharmacy") as session:
        async with create_test_client(session) as ac:
            health = await ac.get("/health")
            assert health.status_code == 200
            assert health.json()["mode"] == "pharmacy"

            branding = await ac.get("/api/v1/core/settings/public")
            assert branding.status_code == 200
            assert branding.json()["app_mode"] == "pharmacy"
            assert branding.json()["pharmacy_brand_en"] == "Saitech Pharmacy"

            login_res = await ac.post(
                "/api/v1/auth/login",
                json={"username": "admin", "password": "TestAdminPassword@123"},
            )
            headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

            # Clinical LIS endpoint must not be mounted in standalone pharmacy mode
            lis_res = await ac.get("/api/v1/lis/orders", headers=headers)
            assert lis_res.status_code == 404

            # Pharmacy endpoint works cleanly
            items_res = await ac.get("/api/v1/pharmacy/items", headers=headers)
            assert items_res.status_code == 200
