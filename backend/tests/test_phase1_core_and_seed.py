from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

try:
    import pytest
except ImportError:  # pragma: no cover
    class _DummyPytest:
        @staticmethod
        def raises(exc_type):
            class _RaisesCtx:
                def __enter__(self):
                    return self

                def __exit__(self, et, ev, tb):
                    if et is None:
                        raise AssertionError(f"Expected {exc_type.__name__} to be raised")
                    return issubclass(et, exc_type)

            return _RaisesCtx()

    pytest = _DummyPytest()  # type: ignore[assignment]
from httpx import AsyncClient
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core_infra.config import Settings
from app.core_infra.security import decrypt_secret, encrypt_secret, hash_password, verify_password
from app.modules.accountant.models import CostCenter, JournalEntry, PostingRule
from app.modules.core.models import Branch, DocumentSequence, Location, User
from app.modules.core.services import AccessControlService, DocumentSequenceService
from app.modules.his.models import Invoice, Patient
from app.modules.hr.models import Employee, PayrollRun
from app.modules.lis.models import DeviceMessage, LabOrder, LabResult
from app.modules.pharmacy.models import Batch, PosSale, PurchaseOrder
from app.seeds.clean_seed import DOCUMENT_SEQUENCE_DEFAULTS, CleanSeedOptions, run_clean_seed
from app.shared.exceptions import ForbiddenError


def test_settings_rejects_missing_or_placeholder_credentials() -> None:
    with pytest.raises(PydanticValidationError):
        Settings(
            saitech_environment="production",
            database_url="",
            jwt_secret_key="short",
        )
    with pytest.raises(PydanticValidationError):
        Settings(
            saitech_environment="production",
            database_url="postgresql+asyncpg://u:CHANGE_ME@localhost:5432/db",
            jwt_secret_key="a" * 40,
        )


def test_security_hashing_and_field_encryption() -> None:
    hashed = hash_password("StrongHospitalPwd!99")
    assert hashed.startswith(("$argon2id$", "$2b$"))
    assert verify_password("StrongHospitalPwd!99", hashed)
    assert not verify_password("WrongPassword", hashed)

    secret = "device-api-key-mindray-bc6800"
    encrypted = encrypt_secret(secret)
    assert encrypted != secret
    assert decrypt_secret(encrypted) == secret


async def test_clean_seed_starts_blank_with_all_sequences_at_1(db_session: AsyncSession) -> None:
    # Zero patient, clinical, lab, pharmacy, accounting, or HR transaction records
    for model in (
        Patient,
        Invoice,
        LabOrder,
        LabResult,
        DeviceMessage,
        Batch,
        PurchaseOrder,
        PosSale,
        JournalEntry,
        Employee,
        PayrollRun,
    ):
        count = int((await db_session.execute(select(func.count()).select_from(model))).scalar_one())
        assert count == 0, f"Expected 0 rows in {model.__tablename__}, found {count}"

    # All posting rules and cost centers are populated without hardcoded IDs
    posting_rules_count = int(
        (await db_session.execute(select(func.count()).select_from(PostingRule))).scalar_one()
    )
    assert posting_rules_count >= 18

    # Every sequence starts at 0 so first allocation produces 1
    branch = (await db_session.execute(select(Branch).where(Branch.code == "MAIN"))).scalar_one()
    seqs = list(
        (
            await db_session.execute(
                select(DocumentSequence).where(DocumentSequence.branch_id == branch.id)
            )
        )
        .scalars()
        .all()
    )
    assert len(seqs) == len(DOCUMENT_SEQUENCE_DEFAULTS)
    for seq in seqs:
        assert seq.current_value == 0

    mrn_1, val_1 = await DocumentSequenceService.next_number(
        db_session, branch_id=branch.id, doc_type="MRN"
    )
    mrn_2, val_2 = await DocumentSequenceService.next_number(
        db_session, branch_id=branch.id, doc_type="MRN"
    )
    inv_1, inv_val_1 = await DocumentSequenceService.next_number(
        db_session, branch_id=branch.id, doc_type="INVOICE"
    )
    assert (mrn_1, val_1) == ("MRN-000001", 1)
    assert (mrn_2, val_2) == ("MRN-000002", 2)
    assert (inv_1, inv_val_1) == ("INV-000001", 1)


async def test_clean_seed_reset_wipes_patients_and_resets_counters_to_1(
    db_session: AsyncSession,
) -> None:
    branch = (await db_session.execute(select(Branch).where(Branch.code == "MAIN"))).scalar_one()
    mrn, _ = await DocumentSequenceService.next_number(
        db_session, branch_id=branch.id, doc_type="MRN"
    )
    db_session.add(
        Patient(
            mrn=mrn,
            branch_id=branch.id,
            full_name_en="Old Patient",
            full_name_ar="مريض قديم",
            gender="M",
            date_of_birth=date(1990, 1, 1),
        )
    )
    await db_session.commit()

    # Run clean_seed with reset=True
    await run_clean_seed(
        db_session,
        CleanSeedOptions(reset=True, admin_password="FreshAdminPassword@123"),
    )

    patient_count = int(
        (await db_session.execute(select(func.count()).select_from(Patient))).scalar_one()
    )
    assert patient_count == 0

    new_branch = (await db_session.execute(select(Branch).where(Branch.code == "MAIN"))).scalar_one()
    fresh_mrn, fresh_val = await DocumentSequenceService.next_number(
        db_session, branch_id=new_branch.id, doc_type="MRN"
    )
    assert fresh_mrn == "MRN-000001"
    assert fresh_val == 1


async def test_auth_login_refresh_rotation_and_reuse_detection(client: AsyncClient) -> None:
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "TestAdminPassword@123"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    assert tokens["token_type"] == "bearer"

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_res.status_code == 200
    profile = me_res.json()
    assert profile["user"]["username"] == "admin"
    assert "SUPER_ADMIN" in profile["roles"]
    assert profile["branding"]["pharmacy_brand_en"] == "Saitech Pharmacy"

    # Rotate refresh token
    refresh_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    rotated = refresh_res.json()
    assert rotated["refresh_token"] != tokens["refresh_token"]

    # Replaying old refresh token triggers reuse detection & revokes the family
    replay_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert replay_res.status_code == 401

    revoked_new_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": rotated["refresh_token"]},
    )
    assert revoked_new_res.status_code == 401


async def test_white_label_settings_audit_and_rbac(client: AsyncClient, db_session: AsyncSession) -> None:
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "TestAdminPassword@123"},
    )
    admin_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # Update white-label hospital name & toggle off dialysis
    update_res = await client.put(
        "/api/v1/core/settings",
        headers=admin_headers,
        json={
            "hospital_name_en": "Al-Noor Specialized Hospital",
            "hospital_name_ar": "مستشفى النور التخصصي",
            "currency_code": "USD",
            "currency_symbol": "$",
            "enabled_modules": {
                "dialysis": False,
                "ophthalmology": True,
                "endoscopy": True,
            },
        },
    )
    assert update_res.status_code == 200
    assert update_res.json()["hospital_name_en"] == "Al-Noor Specialized Hospital"
    assert update_res.json()["enabled_modules"]["dialysis"] is False

    # Verify audit log recorded the change
    audit_res = await client.get(
        "/api/v1/core/audit-logs?table_name=hospital_settings",
        headers=admin_headers,
    )
    assert audit_res.status_code == 200
    assert audit_res.json()["total"] >= 1

    # Create a new Pharmacy location and verify automatic linked Cost Center
    branch = (await db_session.execute(select(Branch).where(Branch.code == "MAIN"))).scalar_one()
    loc_res = await client.post(
        "/api/v1/core/locations",
        headers=admin_headers,
        json={
            "branch_id": str(branch.id),
            "code": "ER_PHARMACY",
            "name_en": "Emergency Pharmacy",
            "name_ar": "صيدلية الطوارئ",
            "location_type": "pharmacy",
            "create_linked_cost_center": True,
        },
    )
    assert loc_res.status_code == 201
    new_loc_id = uuid.UUID(loc_res.json()["id"])
    cc = (
        await db_session.execute(
            select(CostCenter).where(CostCenter.linked_location_id == new_loc_id)
        )
    ).scalar_one_or_none()
    assert cc is not None

    # Create a Cashier user restricted to RECEPTION (view-only on ER_PHARMACY) and approval limit 500
    reception = (
        await db_session.execute(select(Location).where(Location.code == "RECEPTION"))
    ).scalar_one()

    create_user_res = await client.post(
        "/api/v1/core/users",
        headers=admin_headers,
        json={
            "username": "cashier_1",
            "password": "CashierPwd@1234",
            "full_name_en": "Omar Cashier",
            "full_name_ar": "عمر أمين الصندوق",
            "default_branch_id": str(branch.id),
            "role_codes": ["CASHIER"],
            "locations": [
                {
                    "location_id": str(reception.id),
                    "is_default": True,
                    "can_view": True,
                    "can_transact": True,
                },
                {
                    "location_id": str(new_loc_id),
                    "is_default": False,
                    "can_view": True,
                    "can_transact": False,
                },
            ],
            "approval_levels": [
                {
                    "workflow_code": "refund_approval",
                    "approval_level": 1,
                    "max_amount": "500.00",
                    "is_active": True,
                }
            ],
        },
    )
    assert create_user_res.status_code == 201
    cashier_id = uuid.UUID(create_user_res.json()["id"])

    # Login as cashier_1 and verify RBAC blocks admin settings update
    c_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "cashier_1", "password": "CashierPwd@1234"},
    )
    assert c_login.status_code == 200
    c_headers = {"Authorization": f"Bearer {c_login.json()['access_token']}"}

    forbidden_res = await client.put(
        "/api/v1/core/settings",
        headers=c_headers,
        json={"hospital_name_en": "Unauthorized Rename"},
    )
    assert forbidden_res.status_code == 403

    # Verify UserLocations & UserApprovalLevel enforcement
    cashier_user = (await db_session.execute(select(User).where(User.id == cashier_id))).scalar_one()
    await AccessControlService.require_location_access(
        db_session, user=cashier_user, location_id=reception.id, require_transact=True
    )
    with pytest.raises(ForbiddenError):
        await AccessControlService.require_location_access(
            db_session, user=cashier_user, location_id=new_loc_id, require_transact=True
        )

    await AccessControlService.require_approval_authority(
        db_session,
        user=cashier_user,
        workflow_code="refund_approval",
        required_level=1,
        amount=Decimal("250.00"),
    )
    with pytest.raises(ForbiddenError):
        await AccessControlService.require_approval_authority(
            db_session,
            user=cashier_user,
            workflow_code="refund_approval",
            required_level=1,
            amount=Decimal("750.00"),
        )
