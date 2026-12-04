from __future__ import annotations

import argparse
import asyncio
import secrets
import sys
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core_infra.config import get_settings
from app.core_infra.database import ensure_schemas_exist, get_engine, get_session_factory
from app.core_infra.security import hash_password
from app.modules.accountant.models import (
    Account,
    CostCenter,
    FiscalPeriod,
    FiscalYear,
    PostingRule,
)
from app.modules.core.models import (
    Branch,
    DocumentSequence,
    HospitalSettings,
    Location,
    Permission,
    Role,
    RolePermission,
    User,
    UserApprovalLevel,
    UserLocation,
    UserRole,
)
from app.modules.hr.models import LeaveType
from app.modules.lis.models import SpecimenType, TestCategory
from app.shared import model_registry  # noqa: F401
from app.shared.base_model import Base

PERMISSIONS_CATALOG: list[tuple[str, str, str, str]] = [
    # (code, module, name_en, name_ar)
    ("core.settings.read", "core", "View White-Label Settings", "عرض إعدادات النظام"),
    ("core.settings.write", "core", "Manage White-Label Settings", "تعديل إعدادات النظام"),
    ("core.org.read", "core", "View Branches & Locations", "عرض الفروع والأقسام"),
    ("core.org.write", "core", "Manage Branches & Locations", "إدارة الفروع والأقسام"),
    ("core.rbac.read", "core", "View Roles & Permissions", "عرض الأدوار والصلاحيات"),
    ("core.rbac.write", "core", "Manage Roles & Permissions", "إدارة الأدوار والصلاحيات"),
    ("core.users.read", "core", "View Users", "عرض المستخدمين"),
    ("core.users.write", "core", "Manage Users & Access", "إدارة المستخدمين والصلاحيات"),
    ("core.sequences.allocate", "core", "Allocate Document Numbers", "ترقيم المستندات"),
    ("core.audit.read", "core", "View Audit Logs", "عرض سجل التدقيق"),
    # HIS
    ("his.patient.read", "his", "View Patients", "عرض المرضى"),
    ("his.patient.write", "his", "Register & Edit Patients", "تسجيل وتعديل المرضى"),
    ("his.booking.read", "his", "View Bookings", "عرض الحجوزات"),
    ("his.booking.write", "his", "Manage Bookings & Queue", "إدارة الحجوزات والطابور"),
    ("his.encounter.read", "his", "View Clinical Encounters", "عرض الزيارات السريرية"),
    ("his.encounter.write", "his", "Write Clinical Notes & Orders", "كتابة الملاحظات والطلبات الطبية"),
    ("his.inpatient.read", "his", "View Admissions & Wards", "عرض التنويم والأقسام الداخلية"),
    ("his.inpatient.write", "his", "Manage Admissions & MAR", "إدارة التنويم والتمريض"),
    ("his.ot.read", "his", "View Operating Theatre", "عرض العمليات الجراحية"),
    ("his.ot.write", "his", "Manage Surgeries & PACU", "إدارة العمليات والإفاقة"),
    ("his.insurance.read", "his", "View Insurance & Claims", "عرض التأمين والمطالبات"),
    ("his.insurance.write", "his", "Manage Insurance & Preauth", "إدارة التأمين والموافقات"),
    ("his.billing.read", "his", "View Invoices & Commissions", "عرض الفواتير والعمولات"),
    ("his.billing.write", "his", "Create Invoices & Payments", "إصدار الفواتير والتحصيل"),
    # LIS
    ("lis.order.read", "lis", "View Lab Orders", "عرض طلبات المختبر"),
    ("lis.sample.collect", "lis", "Collect & Receive Samples", "سحب واستلام العينات"),
    ("lis.result.enter", "lis", "Enter Lab Results", "إدخال نتائج المختبر"),
    ("lis.result.verify", "lis", "Verify & Release Lab Results", "اعتماد وإصدار نتائج المختبر"),
    ("lis.device.manage", "lis", "Configure Analyzers & Mappings", "إدارة الأجهزة وربط الأكواد"),
    # Pharmacy
    ("pharmacy.item.read", "pharmacy", "View Drugs & Stock", "عرض الأصناف والمخزون"),
    ("pharmacy.item.write", "pharmacy", "Manage Item Master", "إدارة بيانات الأصناف"),
    ("pharmacy.procurement.write", "pharmacy", "Manage PO & GRN", "إدارة أوامر الشراء والاستلام"),
    ("pharmacy.transfer.write", "pharmacy", "Manage Transfers & Stocktake", "إدارة التحويلات والجرد"),
    ("pharmacy.pos.sell", "pharmacy", "Operate Pharmacy POS", "استخدام نقطة بيع الصيدلية"),
    ("pharmacy.pos.discount", "pharmacy", "Apply POS Discounts", "منح خصومات نقطة البيع"),
    # Accountant
    ("accountant.coa.read", "accountant", "View Chart of Accounts", "عرض دليل الحسابات"),
    ("accountant.coa.write", "accountant", "Manage Chart of Accounts", "إدارة دليل الحسابات"),
    ("accountant.journal.read", "accountant", "View Journals & Statements", "عرض القيود والقوائم المالية"),
    ("accountant.journal.post", "accountant", "Post Journal Entries & Vouchers", "ترحيل القيود والسندات"),
    ("accountant.assets.write", "accountant", "Manage Fixed Assets", "إدارة الأصول الثابتة"),
    # HR
    ("hr.employee.read", "hr", "View Employees", "عرض الموظفين"),
    ("hr.employee.write", "hr", "Manage Employees & Leaves", "إدارة الموظفين والإجازات"),
    ("hr.payroll.run", "hr", "Process Payroll", "إعداد وترحيل الرواتب"),
]

ROLE_DEFINITIONS: list[tuple[str, str, str, list[str]]] = [
    ("SUPER_ADMIN", "Super Administrator", "مدير النظام العام", [p[0] for p in PERMISSIONS_CATALOG]),
    (
        "HOSPITAL_DIRECTOR",
        "Hospital Director",
        "مدير المستشفى",
        [p[0] for p in PERMISSIONS_CATALOG if not p[0].startswith("core.rbac.")],
    ),
    (
        "PHYSICIAN",
        "Physician",
        "طبيب",
        [
            "his.patient.read",
            "his.booking.read",
            "his.encounter.read",
            "his.encounter.write",
            "his.inpatient.read",
            "his.ot.read",
            "his.ot.write",
            "lis.order.read",
            "pharmacy.item.read",
        ],
    ),
    (
        "NURSE",
        "Nurse",
        "تمريض",
        [
            "his.patient.read",
            "his.booking.read",
            "his.encounter.read",
            "his.inpatient.read",
            "his.inpatient.write",
            "his.ot.read",
            "lis.order.read",
            "lis.sample.collect",
        ],
    ),
    (
        "LAB_DIRECTOR",
        "Laboratory Director",
        "مدير المختبر",
        [
            "his.patient.read",
            "lis.order.read",
            "lis.sample.collect",
            "lis.result.enter",
            "lis.result.verify",
            "lis.device.manage",
        ],
    ),
    (
        "LAB_TECH",
        "Laboratory Technician",
        "فني مختبر",
        ["his.patient.read", "lis.order.read", "lis.sample.collect", "lis.result.enter"],
    ),
    (
        "PHARMACIST",
        "Pharmacist",
        "صيدلي",
        [
            "his.patient.read",
            "pharmacy.item.read",
            "pharmacy.item.write",
            "pharmacy.procurement.write",
            "pharmacy.transfer.write",
            "pharmacy.pos.sell",
            "pharmacy.pos.discount",
        ],
    ),
    (
        "CASHIER",
        "Reception & Cashier",
        "الاستقبال والصندوق",
        [
            "core.sequences.allocate",
            "his.patient.read",
            "his.patient.write",
            "his.booking.read",
            "his.booking.write",
            "his.insurance.read",
            "his.billing.read",
            "his.billing.write",
            "pharmacy.pos.sell",
        ],
    ),
    (
        "ACCOUNTANT",
        "Accountant",
        "محاسب",
        [
            "his.billing.read",
            "his.insurance.read",
            "accountant.coa.read",
            "accountant.coa.write",
            "accountant.journal.read",
            "accountant.journal.post",
            "accountant.assets.write",
        ],
    ),
    (
        "HR_MANAGER",
        "HR & Payroll Manager",
        "مدير الموارد البشرية",
        ["hr.employee.read", "hr.employee.write", "hr.payroll.run", "core.users.read"],
    ),
    (
        "LIS_DEVICE_SERVICE",
        "LIS Automated Device Service",
        "حساب خدمة أجهزة المختبر",
        ["lis.order.read", "lis.result.enter"],
    ),
]

DOCUMENT_SEQUENCE_DEFAULTS: list[tuple[str, str, int, str]] = [
    ("MRN", "MRN", 6, "never"),
    ("BOOKING", "BKG", 6, "yearly"),
    ("ENCOUNTER", "ENC", 6, "yearly"),
    ("CLINICAL_ORDER", "ORD", 6, "yearly"),
    ("RX", "RX", 6, "yearly"),
    ("ADMISSION", "ADM", 6, "yearly"),
    ("SURGERY", "OT", 6, "yearly"),
    ("PREAUTH", "PA", 6, "yearly"),
    ("CLAIM", "CLM", 6, "yearly"),
    ("INVOICE", "INV", 6, "yearly"),
    ("RECEIPT", "RCP", 6, "yearly"),
    ("LAB_NO", "LAB", 6, "yearly"),
    ("SAMPLE_BARCODE", "SMP", 6, "yearly"),
    ("PO", "PO", 6, "yearly"),
    ("GRN", "GRN", 6, "yearly"),
    ("GDN", "GDN", 6, "yearly"),
    ("REQ", "REQ", 6, "yearly"),
    ("TRANSFER", "TRF", 6, "yearly"),
    ("RETURN", "RET", 6, "yearly"),
    ("STOCKTAKE", "STK", 6, "yearly"),
    ("POS_SALE", "POS", 6, "yearly"),
    ("JOURNAL", "JV", 6, "yearly"),
    ("RECEIPT_VOUCHER", "RV", 6, "yearly"),
    ("PAYMENT_VOUCHER", "PV", 6, "yearly"),
    ("EMPLOYEE", "EMP", 5, "never"),
    ("LOAN", "LN", 6, "yearly"),
    ("PAYROLL", "PAY", 6, "yearly"),
]


@dataclass
class CleanSeedOptions:
    reset: bool = False
    app_mode: str = "his"
    hospital_name_en: str = "Saitech Medical Center"
    hospital_name_ar: str = "مركز سايتك الطبي"
    currency_code: str = "SAR"
    currency_symbol: str = "SAR"
    currency_decimals: int = 2
    default_locale: str = "ar"
    admin_username: str = "admin"
    admin_email: str = "admin@saitech.local"
    admin_password: str = ""
    lis_service_username: str = "lis_device_svc"


async def _truncate_all_tables(session: AsyncSession) -> None:
    """Clear every table in reverse dependency order for clean hospital onboarding."""
    dialect = session.bind.dialect.name if session.bind is not None else "postgresql"
    if dialect == "postgresql":
        table_names = [f'"{t.schema}"."{t.name}"' for t in reversed(Base.metadata.sorted_tables)]
        if table_names:
            await session.execute(
                text(f"TRUNCATE TABLE {', '.join(table_names)} RESTART IDENTITY CASCADE")
            )
    else:
        await session.execute(text("PRAGMA foreign_keys=OFF"))
        for table in reversed(Base.metadata.sorted_tables):
            await session.execute(delete(table))
        await session.execute(text("PRAGMA foreign_keys=ON"))
    await session.flush()


async def run_clean_seed(session: AsyncSession, options: CleanSeedOptions | None = None) -> dict[str, str]:
    """Initialize a completely blank Saitech HIS / Pharmacy database with all sequences at 0 (next = 1)."""
    settings = get_settings()
    opts = options or CleanSeedOptions(
        app_mode=settings.saitech_app_mode,
        currency_code=settings.seed_default_currency,
        currency_symbol=settings.seed_currency_symbol,
        currency_decimals=settings.seed_currency_decimals,
        default_locale=settings.seed_default_locale,
        admin_username=settings.seed_admin_username,
        admin_email=settings.seed_admin_email,
        admin_password=settings.seed_admin_password,
    )

    if opts.reset:
        await _truncate_all_tables(session)
    else:
        existing_settings = (await session.execute(select(func.count()).select_from(HospitalSettings))).scalar_one()
        if int(existing_settings) > 0:
            return {"status": "already_initialized"}

    admin_pwd = opts.admin_password or secrets.token_urlsafe(16)
    lis_svc_pwd = secrets.token_urlsafe(24)

    # 1. White-Label Hospital Settings
    hospital_settings = HospitalSettings(
        hospital_name_en=opts.hospital_name_en,
        hospital_name_ar=opts.hospital_name_ar,
        pharmacy_brand_en="Saitech Pharmacy",
        pharmacy_brand_ar="صيدلية سايتك",
        accountant_brand_en="Accountant",
        accountant_brand_ar="المحاسب",
        currency_code=opts.currency_code,
        currency_symbol=opts.currency_symbol,
        currency_decimals=opts.currency_decimals,
        default_locale=opts.default_locale,
        app_mode=opts.app_mode,
    )
    session.add(hospital_settings)

    # 2. Main Branch & Default Locations
    main_branch = Branch(
        code="MAIN",
        name_en="Main Branch",
        name_ar="الفرع الرئيسي",
        is_main=True,
        is_active=True,
    )
    session.add(main_branch)
    await session.flush()

    default_locations_spec: list[tuple[str, str, str, str]] = [
        ("RECEPTION", "Main Reception", "الاستقبال الرئيسي", "reception"),
        ("MAIN_LAB", "Central Laboratory", "المختبر المركزي", "lab"),
        ("CENTRAL_STORE", "Central Medical Store", "المستودع الطبي المركزي", "warehouse"),
        ("MAIN_PHARMACY", "Main Outpatient Pharmacy", "الصيدلية الرئيسية", "pharmacy"),
        ("FINANCE", "Finance & Accounting", "الإدارة المالية والمحاسبة", "finance"),
    ]
    locations: dict[str, Location] = {}
    for code, name_en, name_ar, loc_type in default_locations_spec:
        loc = Location(
            branch_id=main_branch.id,
            code=code,
            name_en=name_en,
            name_ar=name_ar,
            location_type=loc_type,
            is_active=True,
        )
        session.add(loc)
        locations[code] = loc
    await session.flush()

    # 3. Linked Cost Centers for Every Default Location
    for code, loc in locations.items():
        session.add(
            CostCenter(
                code=f"CC-MAIN-{code}"[:40],
                name_en=loc.name_en,
                name_ar=loc.name_ar,
                linked_location_id=loc.id,
                is_active=True,
            )
        )

    # 4. Permissions & System Roles
    perm_map: dict[str, Permission] = {}
    for code, module, name_en, name_ar in PERMISSIONS_CATALOG:
        perm = Permission(code=code, module=module, name_en=name_en, name_ar=name_ar)
        session.add(perm)
        perm_map[code] = perm
    await session.flush()

    role_map: dict[str, Role] = {}
    for role_code, name_en, name_ar, perm_codes in ROLE_DEFINITIONS:
        role = Role(code=role_code, name_en=name_en, name_ar=name_ar, is_system=True)
        session.add(role)
        await session.flush()
        for pcode in perm_codes:
            session.add(RolePermission(role_id=role.id, permission_id=perm_map[pcode].id))
        role_map[role_code] = role

    # 5. Admin Superuser & LIS Device Service Account
    admin_user = User(
        username=opts.admin_username,
        email=opts.admin_email,
        password_hash=hash_password(admin_pwd),
        full_name_en="System Administrator",
        full_name_ar="مدير النظام",
        locale=opts.default_locale,
        is_active=True,
        is_superuser=True,
        must_change_password=True,
        default_branch_id=main_branch.id,
    )
    lis_service_user = User(
        username=opts.lis_service_username,
        email=None,
        password_hash=hash_password(lis_svc_pwd),
        full_name_en="LIS Device Listener Service",
        full_name_ar="خدمة ربط أجهزة المختبر",
        locale="en",
        is_active=True,
        is_superuser=False,
        is_service_account=True,
        must_change_password=False,
        default_branch_id=main_branch.id,
    )
    session.add_all([admin_user, lis_service_user])
    await session.flush()

    session.add(
        UserRole(user_id=admin_user.id, role_id=role_map["SUPER_ADMIN"].id, branch_id=main_branch.id)
    )
    session.add(
        UserRole(
            user_id=lis_service_user.id,
            role_id=role_map["LIS_DEVICE_SERVICE"].id,
            branch_id=main_branch.id,
        )
    )
    session.add(
        UserLocation(
            user_id=lis_service_user.id,
            location_id=locations["MAIN_LAB"].id,
            is_default=True,
            can_view=True,
            can_transact=True,
        )
    )
    session.add(
        UserApprovalLevel(
            user_id=admin_user.id,
            workflow_code="po_approval",
            approval_level=5,
            max_amount=None,
            is_active=True,
        )
    )

    # 6. Document Sequences Reset to 0 (so the very first document generated is 1)
    for doc_type, prefix, padding, reset_policy in DOCUMENT_SEQUENCE_DEFAULTS:
        session.add(
            DocumentSequence(
                branch_id=main_branch.id,
                doc_type=doc_type,
                prefix=prefix,
                current_value=0,
                padding=padding,
                reset_policy=reset_policy,
                fiscal_year=0,
            )
        )

    # 7. Bilingual Standard Chart of Accounts Skeleton & Dynamic Posting Rules
    coa_roots = {
        "1": ("1000", "Assets", "الأصول", "asset", "debit", 1, True),
        "2": ("2000", "Liabilities", "الالتزامات", "liability", "credit", 1, True),
        "3": ("3000", "Equity", "حقوق الملكية", "equity", "credit", 1, True),
        "4": ("4000", "Revenue", "الإيرادات", "revenue", "credit", 1, True),
        "5": ("5000", "Expenses", "المصروفات", "expense", "debit", 1, True),
    }
    root_accounts: dict[str, Account] = {}
    for key, (code, name_en, name_ar, acc_type, norm, level, is_grp) in coa_roots.items():
        acc = Account(
            account_code=code,
            name_en=name_en,
            name_ar=name_ar,
            account_type=acc_type,
            normal_balance=norm,
            level=level,
            is_group=is_grp,
            allow_direct_posting=False,
        )
        session.add(acc)
        root_accounts[key] = acc
    await session.flush()

    posting_accounts_spec: list[tuple[str, str, str, str, str, str, str]] = [
        # (rule_code, module, code, name_en, name_ar, root_key, description)
        ("CASH_DEFAULT", "accountant", "1101", "Main Cashbox", "الصندوق الرئيسي", "1", "Default cashbox GL"),
        ("BANK_DEFAULT", "accountant", "1102", "Main Bank Account", "البنك الرئيسي", "1", "Default bank GL"),
        ("AR_PATIENT", "his", "1110", "Patient Receivables", "ذمم المرضى", "1", "Patient balances"),
        ("AR_INSURANCE", "his", "1111", "Insurance & TPA Receivables", "ذمم شركات التأمين", "1", "Insurance claims AR"),
        ("AR_POS_CUSTOMER", "pharmacy", "1112", "Pharmacy Customer Receivables", "ذمم عملاء الصيدلية", "1", "Standalone pharmacy AR"),
        ("INVENTORY_ASSET", "pharmacy", "1130", "Medical & Drug Inventory", "مخزون الأدوية والمستلزمات", "1", "Inventory asset"),
        ("FIXED_ASSET_DEFAULT", "accountant", "1201", "Medical & IT Equipment", "الأجهزة والمعدات الطبية", "1", "Fixed assets cost"),
        ("ACCUM_DEPR_DEFAULT", "accountant", "1290", "Accumulated Depreciation", "مجمع الإهلاك", "1", "Accumulated depreciation"),
        ("AP_SUPPLIER", "pharmacy", "2101", "Supplier Payables", "ذمم الموردين", "2", "Trade payables"),
        ("TAX_PAYABLE", "accountant", "2110", "VAT / Tax Payable", "ضريبة القيمة المضافة المستحقة", "2", "Output tax payable"),
        ("PAYROLL_PAYABLE", "hr", "2120", "Salaries Payable", "رواتب مستحقة الدفع", "2", "Accrued payroll"),
        ("DOCTOR_COMMISSION_PAYABLE", "his", "2125", "Doctor Commissions Payable", "مستحقات عمولات الأطباء", "2", "Accrued doctor fees"),
        ("RETAINED_EARNINGS", "accountant", "3200", "Retained Earnings", "الأرباح المبقاة", "3", "Retained earnings"),
        ("HIS_REVENUE_DEFAULT", "his", "4101", "Medical Services Revenue", "إيرادات الخدمات الطبية", "4", "Clinical & OT revenue"),
        ("PHARMACY_SALES_REVENUE", "pharmacy", "4102", "Pharmacy Sales Revenue", "إيرادات مبيعات الصيدلية", "4", "Pharmacy & POS sales"),
        ("PHARMACY_COGS", "pharmacy", "5101", "Cost of Pharmacy Goods Sold", "تكلفة مبيعات الصيدلية", "5", "Pharmacy COGS"),
        ("INVENTORY_ADJUSTMENT", "pharmacy", "5105", "Inventory Variance & Expiry Loss", "فروقات الجرد والتالف", "5", "Stocktake variance"),
        ("PAYROLL_EXPENSE", "hr", "5201", "Salaries & Wages Expense", "مصروف الرواتب والأجور", "5", "Payroll expense"),
        ("DOCTOR_COMMISSION_EXPENSE", "his", "5205", "Doctor Commission Expense", "مصروف نسب الأطباء", "5", "Doctor share expense"),
        ("DEPRECIATION_EXPENSE", "accountant", "5301", "Depreciation Expense", "مصروف الإهلاك", "5", "Monthly asset depreciation"),
    ]
    for rule_code, module, acc_code, name_en, name_ar, root_key, desc in posting_accounts_spec:
        root_acc = root_accounts[root_key]
        acc = Account(
            account_code=acc_code,
            parent_id=root_acc.id,
            name_en=name_en,
            name_ar=name_ar,
            account_type=root_acc.account_type,
            normal_balance="credit" if rule_code == "ACCUM_DEPR_DEFAULT" else root_acc.normal_balance,
            level=2,
            is_group=False,
            allow_direct_posting=True,
        )
        session.add(acc)
        await session.flush()
        session.add(
            PostingRule(
                rule_code=rule_code,
                module=module,
                description=desc,
                account_id=acc.id,
            )
        )

    # 8. Active Fiscal Year & 12 Monthly Periods
    current_year = datetime.now(timezone.utc).year
    fy = FiscalYear(
        year_code=str(current_year),
        start_date=date(current_year, 1, 1),
        end_date=date(current_year, 12, 31),
        is_closed=False,
    )
    session.add(fy)
    await session.flush()
    for month in range(1, 13):
        m_start = date(current_year, month, 1)
        m_end = (
            date(current_year, 12, 31)
            if month == 12
            else date(current_year, month + 1, 1).fromordinal(
                date(current_year, month + 1, 1).toordinal() - 1
            )
        )
        session.add(
            FiscalPeriod(
                fiscal_year_id=fy.id,
                period_number=month,
                name=f"{current_year}-{month:02d}",
                start_date=m_start,
                end_date=m_end,
                is_closed=False,
            )
        )

    # 9. Structural Empty-Hospital Lookups (Zero patient/transaction data)
    for code, name_en, name_ar in [
        ("HEM", "Hematology", "أمراض الدم"),
        ("CHEM", "Clinical Chemistry", "الكيمياء السريرية"),
        ("IMM", "Immunology & Serology", "المناعة والأمصال"),
        ("MICRO", "Microbiology", "الأحياء الدقيقة"),
        ("URINE", "Urinalysis", "تحليل البول"),
    ]:
        session.add(TestCategory(code=code, name_en=name_en, name_ar=name_ar))

    for code, name_en, name_ar, color in [
        ("EDTA_BLOOD", "Whole Blood (EDTA)", "دم كامل (EDTA)", "Purple"),
        ("SERUM", "Serum (Gel/Plain)", "مصل (Serum)", "Yellow/Red"),
        ("CITRATE", "Citrated Plasma", "بلازما (Citrate)", "Blue"),
        ("URINE", "Urine", "بول", "Amber"),
        ("STOOL", "Stool", "براز", "Brown"),
    ]:
        session.add(
            SpecimenType(code=code, name_en=name_en, name_ar=name_ar, container_color=color)
        )

    for code, name_en, name_ar, quota, is_paid in [
        ("ANNUAL", "Annual Leave", "إجازة سنوية", 21, True),
        ("SICK", "Sick Leave", "إجازة مرضية", 15, True),
        ("UNPAID", "Unpaid Leave", "إجازة بدون راتب", 30, False),
    ]:
        session.add(
            LeaveType(
                code=code,
                name_en=name_en,
                name_ar=name_ar,
                annual_quota_days=quota,
                is_paid=is_paid,
            )
        )

    await session.commit()
    return {
        "status": "initialized",
        "branch_code": main_branch.code,
        "admin_username": opts.admin_username,
        "generated_admin_password": "" if opts.admin_password else admin_pwd,
        "sequences_initialized": str(len(DOCUMENT_SEQUENCE_DEFAULTS)),
    }


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Saitech HIS Clean Database Initializer & Reset Tool")
    parser.add_argument("--reset", action="store_true", help="Truncate all tables and reset sequences to 1")
    parser.add_argument(
        "--confirm-reset",
        action="store_true",
        help="Required confirmation flag when --reset is passed",
    )
    parser.add_argument("--mode", choices=["his", "pharmacy"], default=None)
    parser.add_argument("--hospital-name-en", default="Saitech Medical Center")
    parser.add_argument("--hospital-name-ar", default="مركز سايتك الطبي")
    parser.add_argument("--currency", default=None)
    parser.add_argument("--locale", choices=["ar", "en"], default=None)
    parser.add_argument("--admin-password", default=None)
    return parser.parse_args(argv)


async def _async_main(args: argparse.Namespace) -> int:
    if args.reset and not args.confirm_reset:
        print("Refusing destructive reset without --confirm-reset flag.", file=sys.stderr)
        return 2

    settings = get_settings()
    engine = get_engine()
    await ensure_schemas_exist(engine)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    opts = CleanSeedOptions(
        reset=args.reset,
        app_mode=args.mode or settings.saitech_app_mode,
        hospital_name_en=args.hospital_name_en,
        hospital_name_ar=args.hospital_name_ar,
        currency_code=args.currency or settings.seed_default_currency,
        currency_symbol=args.currency or settings.seed_currency_symbol,
        currency_decimals=settings.seed_currency_decimals,
        default_locale=args.locale or settings.seed_default_locale,
        admin_username=settings.seed_admin_username,
        admin_email=settings.seed_admin_email,
        admin_password=args.admin_password or settings.seed_admin_password,
    )
    factory = get_session_factory()
    async with factory() as session:
        result = await run_clean_seed(session, opts)
    print(f"clean_seed completed: status={result['status']}")
    if result.get("generated_admin_password"):
        print(
            f"Generated one-time admin password for '{result['admin_username']}': "
            f"{result['generated_admin_password']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_async_main(_parse_args(sys.argv[1:]))))
