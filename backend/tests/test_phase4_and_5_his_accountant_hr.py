from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accountant.models import CostCenter
from app.modules.core.models import Branch, Location
from app.modules.pharmacy.models import Batch


async def test_his_clinical_inpatient_ot_insurance_accountant_and_hr_payroll(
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

    # 1. Create a Clinic location (auto-creates Cost Center) & Doctor employee
    clinic_res = await client.post(
        "/api/v1/core/locations",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "code": "CARDIO_CLINIC",
            "name_en": "Cardiology Clinic",
            "name_ar": "عيادة القلب",
            "location_type": "clinic",
            "create_linked_cost_center": True,
        },
    )
    assert clinic_res.status_code == 201
    clinic_id = clinic_res.json()["id"]

    doc_res = await client.post(
        "/api/v1/hr/employees",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "full_name_en": "Dr. Kareem Heart",
            "full_name_ar": "د. كريم للقلب",
            "staff_category": "doctor",
            "job_title": "Cardiologist",
            "specialty": "Cardiology",
            "hire_date": "2026-01-01",
            "bank_name": "Al-Rajhi",
            "bank_iban": "SA100000000000000001",
            "basic_salary": "10000.00",
        },
    )
    assert doc_res.status_code == 201
    assert doc_res.json()["employee_no"] == "EMP-00001"
    doc_id = doc_res.json()["id"]

    # Create employee loan (1200 over 4 months -> 300/month)
    today = datetime.now(timezone.utc).date()
    loan_res = await client.post(
        "/api/v1/hr/loans",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "employee_id": doc_id,
            "issue_date": str(today),
            "total_amount": "1200.00",
            "installments_count": 4,
            "start_year": today.year,
            "start_month": today.month,
        },
    )
    assert loan_res.status_code == 201
    assert loan_res.json()["loan_no"] == "LN-000001"

    # 2. Register Patient & Book Appointment -> Check-in -> Encounter -> ICD & Clinical Order -> e-Rx
    pat_res = await client.post(
        "/api/v1/his/patients",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "full_name_en": "Layla Mansour",
            "full_name_ar": "ليلى منصور",
            "gender": "F",
            "date_of_birth": "1985-04-12",
            "phone": "+96650000001",
        },
    )
    assert pat_res.status_code == 201
    assert pat_res.json()["mrn"] == "MRN-000001"
    pat_id = pat_res.json()["id"]

    svc_res = await client.post(
        "/api/v1/his/services",
        headers=headers,
        json={
            "code": "CONS-CARD",
            "name_en": "Cardiology Consultation",
            "name_ar": "استشارة قلبية",
            "category": "consultation",
            "department_location_id": clinic_id,
            "base_price": "500.00",
            "default_doctor_commission_pct": "30.00",
        },
    )
    assert svc_res.status_code == 201
    svc_id = svc_res.json()["id"]

    bkg_res = await client.post(
        "/api/v1/his/bookings",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "patient_id": pat_id,
            "doctor_staff_id": doc_id,
            "clinic_location_id": clinic_id,
            "appointment_date": str(today),
        },
    )
    assert bkg_res.status_code == 201
    assert bkg_res.json()["queue_number"] == 1
    bkg_id = bkg_res.json()["id"]

    chk_res = await client.post(f"/api/v1/his/bookings/{bkg_id}/check-in", headers=headers)
    assert chk_res.status_code == 200
    assert chk_res.json()["status"] == "checked_in"

    enc_res = await client.post(
        "/api/v1/his/encounters",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "patient_id": pat_id,
            "booking_id": bkg_id,
            "doctor_staff_id": doc_id,
            "location_id": clinic_id,
            "chief_complaint": "Chest discomfort",
        },
    )
    assert enc_res.status_code == 201
    enc_id = enc_res.json()["id"]

    # Toggleable specialty check: Cardiology Echo enabled -> succeeds; disable Dialysis -> blocked (403)!
    echo_res = await client.post(
        "/api/v1/his/specialties/cardiology-echo",
        headers=headers,
        json={
            "encounter_id": enc_id,
            "patient_id": pat_id,
            "lvef_pct": "58.0",
            "conclusion": "Normal LV systolic function",
        },
    )
    assert echo_res.status_code == 201

    await client.put(
        "/api/v1/core/settings",
        headers=headers,
        json={"enabled_modules": {"dialysis": False, "cardiology_echo": True}},
    )
    dial_res = await client.post(
        "/api/v1/his/specialties/dialysis",
        headers=headers,
        json={
            "encounter_id": enc_id,
            "patient_id": pat_id,
            "machine_code": "HD-01",
            "access_type": "AVF",
            "pre_weight_kg": "72.5",
            "target_uf_ml": 2000,
            "started_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert dial_res.status_code == 403

    # 3. Insurance Company + Plan (80% coverage on consultations) -> Split-Billed Invoice + Payment + Claim Export
    ins_comp_res = await client.post(
        "/api/v1/his/insurance/companies",
        headers=headers,
        json={"code": "BUPA", "name_en": "Bupa Arabia", "name_ar": "بوبا العربية", "is_tpa": True},
    )
    assert ins_comp_res.status_code == 201
    comp_id = ins_comp_res.json()["id"]

    plan_res = await client.post(
        "/api/v1/his/insurance/plans",
        headers=headers,
        json={
            "company_id": comp_id,
            "plan_code": "GOLD",
            "name_en": "Gold Plan",
            "name_ar": "الفئة الذهبية",
            "default_copay_pct": "20.0",
            "valid_from": str(today - timedelta(days=30)),
            "valid_to": str(today + timedelta(days=365)),
            "dept_rules": [
                {
                    "service_category": "consultation",
                    "coverage_pct": "80.0",
                    "copay_pct": "20.0",
                }
            ],
        },
    )
    assert plan_res.status_code == 201
    plan_id = plan_res.json()["id"]

    pol_res = await client.post(
        "/api/v1/his/insurance/patient-policies",
        headers=headers,
        json={
            "patient_id": pat_id,
            "plan_id": plan_id,
            "policy_number": "POL-8899",
            "card_number": "CARD-8899",
            "valid_from": str(today - timedelta(days=30)),
            "valid_to": str(today + timedelta(days=365)),
        },
    )
    assert pol_res.status_code == 201
    pol_id = pol_res.json()["id"]

    # Create Invoice for 500 -> Insurance Share 400 (80%), Patient Share 100 (20%), Doctor Commission 150 (30%)
    inv_res = await client.post(
        "/api/v1/his/invoices",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "patient_id": pat_id,
            "encounter_id": enc_id,
            "patient_policy_id": pol_id,
            "lines": [
                {
                    "service_id": svc_id,
                    "qty": "1",
                    "performing_doctor_id": doc_id,
                    "department_location_id": clinic_id,
                }
            ],
        },
    )
    assert inv_res.status_code == 201
    inv = inv_res.json()
    assert inv["invoice_no"] == "INV-000001"
    assert Decimal(inv["patient_share"]) == Decimal("100.0000")
    assert Decimal(inv["insurance_share"]) == Decimal("400.0000")

    # Cashier collects Patient Share (100)
    pmt_res = await client.post(
        f"/api/v1/his/invoices/{inv['id']}/payments",
        headers=headers,
        json={"branch_id": str(branch.id), "payment_method": "cash", "amount": "100.00"},
    )
    assert pmt_res.status_code == 201
    assert pmt_res.json()["receipt_no"] == "RCP-000001"

    # Export consolidated insurance claim
    claim_res = await client.post(
        "/api/v1/his/insurance/claims/export",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "company_id": comp_id,
            "period_from": str(today),
            "period_to": str(today),
        },
    )
    assert claim_res.status_code == 200
    assert claim_res.json()["claim_no"] == "CLM-000001"
    assert Decimal(claim_res.json()["total_claimed"]) == Decimal("400.0000")

    # 4. OT Surgery + Consumable Auto-Deducted via FEFO GDN from Central Store
    cons_item = await client.post(
        "/api/v1/pharmacy/items",
        headers=headers,
        json={
            "item_code": "SUT-01",
            "trade_name_en": "Vicryl Suture 2-0",
            "trade_name_ar": "خيط جراحي فايكريل",
            "cost_price": "15.00",
            "sale_price": "30.00",
            "is_consumable": True,
        },
    )
    cons_item_id = cons_item.json()["id"]
    sup = await client.post(
        "/api/v1/pharmacy/suppliers",
        headers=headers,
        json={"code": "MEDSUP", "name_en": "Med Supplies", "name_ar": "التجهيزات الطبية"},
    )
    await client.post(
        "/api/v1/pharmacy/grns",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "supplier_id": sup.json()["id"],
            "warehouse_location_id": str(central_store.id),
            "items": [
                {
                    "item_id": cons_item_id,
                    "lot_number": "SUT-LOT-1",
                    "expiry_date": str(today + timedelta(days=300)),
                    "qty_received": "10",
                    "unit_cost": "15.00",
                }
            ],
        },
    )

    ot_loc = await client.post(
        "/api/v1/core/locations",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "code": "OT_SUITE",
            "name_en": "Main OT Suite",
            "name_ar": "جناح العمليات",
            "location_type": "ot",
        },
    )
    theatre = await client.post(
        "/api/v1/his/ot/theatres",
        headers=headers,
        json={
            "location_id": ot_loc.json()["id"],
            "theatre_code": "OR-1",
            "name_en": "Operating Room 1",
            "name_ar": "غرفة عمليات ١",
        },
    )
    now_dt = datetime.now(timezone.utc)
    surg = await client.post(
        "/api/v1/his/ot/surgeries",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "patient_id": pat_id,
            "theatre_id": theatre.json()["id"],
            "lead_surgeon_id": doc_id,
            "procedure_service_id": svc_id,
            "scheduled_start": now_dt.isoformat(),
            "scheduled_end": (now_dt + timedelta(hours=2)).isoformat(),
        },
    )
    assert surg.status_code == 201
    surg_id = surg.json()["id"]

    ot_cons_res = await client.post(
        f"/api/v1/his/ot/surgeries/{surg_id}/consumables",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "warehouse_location_id": str(central_store.id),
            "pharmacy_item_id": cons_item_id,
            "quantity": "2",
        },
    )
    assert ot_cons_res.status_code == 200
    assert ot_cons_res.json()["gdn_id"] is not None
    rem_batch = (
        await db_session.execute(select(Batch).where(Batch.lot_number == "SUT-LOT-1"))
    ).scalar_one()
    assert rem_batch.qty_on_hand == Decimal("8.0000")

    # 5. HR Payroll Run: Imports Doctor's 150 Commission + Basic 10000 - Loan Installment 300 = 9850 Net
    pay_res = await client.post(
        "/api/v1/hr/payroll/runs",
        headers=headers,
        json={"branch_id": str(branch.id), "year": today.year, "month": today.month},
    )
    assert pay_res.status_code == 201
    run = pay_res.json()
    assert Decimal(run["total_gross"]) == Decimal("10150.0000")
    assert Decimal(run["total_deductions"]) == Decimal("300.0000")
    assert Decimal(run["total_net"]) == Decimal("9850.0000")

    post_pay_res = await client.post(f"/api/v1/hr/payroll/runs/{run['id']}/post", headers=headers)
    assert post_pay_res.status_code == 200
    assert post_pay_res.json()["status"] == "posted"

    # 6. Fixed Asset + Monthly Depreciation + Accountant Financial Statements Verification
    cat_res = await client.post(
        "/api/v1/accountant/fixed-asset-categories",
        headers=headers,
        json={
            "code": "MED_EQ",
            "name_en": "Medical Equipment",
            "name_ar": "أجهزة طبية",
            "useful_life_months": 60,
        },
    )
    assert cat_res.status_code == 201
    asset_res = await client.post(
        "/api/v1/accountant/fixed-assets",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "asset_code": "FA-ECHO-01",
            "name_en": "GE Vivid Echo Machine",
            "name_ar": "جهاز إيكو للقلب",
            "category_id": cat_res.json()["id"],
            "acquisition_date": str(today),
            "acquisition_cost": "60000.00",
            "salvage_value": "0.00",
        },
    )
    assert asset_res.status_code == 201
    depr_res = await client.post(
        f"/api/v1/accountant/fixed-assets/{asset_res.json()['id']}/depreciate?branch_id={branch.id}&depr_date={today}",
        headers=headers,
    )
    assert depr_res.status_code == 200
    assert Decimal(depr_res.json()["amount"]) == Decimal("1000.00")

    # Verify Trial Balance, Departmental P&L (for Cardiology Clinic), and Balance Sheet are 100% balanced!
    tb_res = await client.get("/api/v1/accountant/reports/trial-balance", headers=headers)
    assert tb_res.status_code == 200
    assert tb_res.json()["is_balanced"] is True

    cc = (
        await db_session.execute(
            select(CostCenter).where(CostCenter.linked_location_id == uuid.UUID(clinic_id))
        )
    ).scalar_one()
    dept_pnl = await client.get(
        f"/api/v1/accountant/reports/income-statement?cost_center_id={cc.id}",
        headers=headers,
    )
    assert dept_pnl.status_code == 200
    assert Decimal(dept_pnl.json()["total_revenue"]) == Decimal("500.0000")

    bs_res = await client.get("/api/v1/accountant/reports/balance-sheet", headers=headers)
    assert bs_res.status_code == 200
    assert bs_res.json()["is_balanced"] is True
