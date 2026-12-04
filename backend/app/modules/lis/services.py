from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.core.models import User
from app.modules.core.services import AuditService, DocumentSequenceService
from app.modules.his.models import Patient
from app.modules.lis.models import (
    Analyzer,
    AnalyzerTestMapping,
    LabOrder,
    LabPanelItem,
    LabResult,
    LabSample,
    LabTest,
    ReferenceRange,
    SpecimenType,
    TestCategory,
)
from app.modules.lis.schemas import (
    AnalyzerCreate,
    AnalyzerMappingInput,
    LabOrderCreate,
    LabResultEntryInput,
    LabTestCreate,
    SampleCollectInput,
    SpecimenTypeCreate,
    TestCategoryCreate,
)
from app.shared.exceptions import ConflictError, DomainValidationError, NotFoundError


class ReferenceRangeEvaluator:
    """Evaluates lab measurement against age- and gender-specific reference ranges."""

    @staticmethod
    async def evaluate_flag(
        session: AsyncSession,
        *,
        lab_test_id: uuid.UUID,
        patient: Patient,
        numeric_value: Decimal | None,
    ) -> tuple[str, ReferenceRange | None]:
        if numeric_value is None:
            return "N", None

        age_days = max(0, (date.today() - patient.date_of_birth).days)
        stmt = (
            select(ReferenceRange)
            .where(
                ReferenceRange.lab_test_id == lab_test_id,
                ReferenceRange.deleted_at.is_(None),
                ReferenceRange.gender.in_([patient.gender, "ALL"]),
                ReferenceRange.age_min_days <= age_days,
                ReferenceRange.age_max_days >= age_days,
            )
            .order_by(
                # Prefer gender-specific range over ALL
                (ReferenceRange.gender == patient.gender).desc(),
                ReferenceRange.age_max_days.asc(),
            )
        )
        ref = (await session.execute(stmt)).scalars().first()
        if ref is None:
            return "N", None

        if ref.critical_low is not None and numeric_value <= ref.critical_low:
            return "LL", ref
        if ref.critical_high is not None and numeric_value >= ref.critical_high:
            return "HH", ref
        if ref.low_normal is not None and numeric_value < ref.low_normal:
            return "L", ref
        if ref.high_normal is not None and numeric_value > ref.high_normal:
            return "H", ref
        return "N", ref


def parse_decimal_or_none(raw_value: str) -> Decimal | None:
    cleaned = raw_value.strip().replace(",", "")
    if cleaned.startswith(("<", ">")):
        cleaned = cleaned[1:].strip()
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


class LisService:
    """LIS Catalog, Orders, Sample Tracking, Manual Result Entry, Verification & Reports."""

    @staticmethod
    async def create_category(
        session: AsyncSession, *, payload: TestCategoryCreate, actor_user_id: uuid.UUID
    ) -> TestCategory:
        dup = (
            await session.execute(select(TestCategory).where(TestCategory.code == payload.code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Category code '{payload.code}' already exists")
        cat = TestCategory(**payload.model_dump(), created_by=actor_user_id, updated_by=actor_user_id)
        session.add(cat)
        await session.commit()
        await session.refresh(cat)
        return cat

    @staticmethod
    async def create_specimen_type(
        session: AsyncSession, *, payload: SpecimenTypeCreate, actor_user_id: uuid.UUID
    ) -> SpecimenType:
        dup = (
            await session.execute(select(SpecimenType).where(SpecimenType.code == payload.code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Specimen type '{payload.code}' already exists")
        spec = SpecimenType(
            **payload.model_dump(), created_by=actor_user_id, updated_by=actor_user_id
        )
        session.add(spec)
        await session.commit()
        await session.refresh(spec)
        return spec

    @staticmethod
    async def create_lab_test(
        session: AsyncSession, *, payload: LabTestCreate, actor_user_id: uuid.UUID
    ) -> LabTest:
        dup = (
            await session.execute(select(LabTest).where(LabTest.test_code == payload.test_code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Lab test code '{payload.test_code}' already exists")

        test_data = payload.model_dump(exclude={"component_test_ids", "reference_ranges"})
        test = LabTest(**test_data, created_by=actor_user_id, updated_by=actor_user_id)
        session.add(test)
        await session.flush()

        for idx, comp_id in enumerate(payload.component_test_ids, start=1):
            session.add(
                LabPanelItem(panel_test_id=test.id, component_test_id=comp_id, sort_order=idx)
            )
        for rr in payload.reference_ranges:
            session.add(
                ReferenceRange(
                    lab_test_id=test.id,
                    **rr.model_dump(),
                    created_by=actor_user_id,
                    updated_by=actor_user_id,
                )
            )
        await session.commit()
        await session.refresh(test)
        return test

    @staticmethod
    async def create_lab_order(
        session: AsyncSession, *, payload: LabOrderCreate, actor_user_id: uuid.UUID
    ) -> tuple[LabOrder, list[LabSample], list[LabResult]]:
        patient = (
            await session.execute(select(Patient).where(Patient.id == payload.patient_id))
        ).scalar_one_or_none()
        if patient is None:
            raise NotFoundError("Patient not found")

        lab_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="LAB_NO"
        )
        order = LabOrder(
            lab_no=lab_no,
            branch_id=payload.branch_id,
            clinical_order_id=payload.clinical_order_id,
            patient_id=payload.patient_id,
            encounter_id=payload.encounter_id,
            priority=payload.priority,
            status="ordered",
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        session.add(order)
        await session.flush()

        requested_tests = list(
            (await session.execute(select(LabTest).where(LabTest.id.in_(payload.test_ids))))
            .scalars()
            .all()
        )
        if not requested_tests:
            raise NotFoundError("No valid lab tests provided")

        # Expand panels into leaf tests
        expanded_tests: dict[uuid.UUID, LabTest] = {}
        for t in requested_tests:
            if t.is_panel:
                comp_ids = list(
                    (
                        await session.execute(
                            select(LabPanelItem.component_test_id)
                            .where(LabPanelItem.panel_test_id == t.id)
                            .order_by(LabPanelItem.sort_order)
                        )
                    )
                    .scalars()
                    .all()
                )
                if comp_ids:
                    comps = (
                        await session.execute(select(LabTest).where(LabTest.id.in_(comp_ids)))
                    ).scalars().all()
                    for c in comps:
                        expanded_tests[c.id] = c
                else:
                    expanded_tests[t.id] = t
            else:
                expanded_tests[t.id] = t

        # Group required specimens cleanly by specimen_type_id
        default_spec = (
            await session.execute(select(SpecimenType).order_by(SpecimenType.code))
        ).scalars().first()
        spec_ids = {
            t.specimen_type_id or (default_spec.id if default_spec else None)
            for t in expanded_tests.values()
        }
        samples_by_spec: dict[uuid.UUID, LabSample] = {}
        for sid in sorted([s for s in spec_ids if s is not None], key=str):
            smp_barcode, _ = await DocumentSequenceService.next_number(
                session, branch_id=payload.branch_id, doc_type="SAMPLE_BARCODE"
            )
            smp = LabSample(
                sample_barcode=smp_barcode,
                lab_order_id=order.id,
                specimen_type_id=sid,
                status="pending",
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            session.add(smp)
            await session.flush()
            samples_by_spec[sid] = smp

        results: list[LabResult] = []
        for test in expanded_tests.values():
            sid = test.specimen_type_id or (default_spec.id if default_spec else None)
            smp_id = samples_by_spec[sid].id if sid and sid in samples_by_spec else None
            res = LabResult(
                lab_order_id=order.id,
                lab_test_id=test.id,
                sample_id=smp_id,
                raw_value="",
                numeric_value=None,
                unit=test.unit,
                flag="N",
                source="manual",
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            session.add(res)
            results.append(res)

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="CREATE_LAB_ORDER",
            schema_name="lis",
            table_name="lab_orders",
            record_id=order.id,
            new_values={"lab_no": order.lab_no, "test_count": len(results)},
        )
        await session.commit()
        await session.refresh(order)
        return order, list(samples_by_spec.values()), results

    @staticmethod
    async def update_sample_status(
        session: AsyncSession, *, payload: SampleCollectInput, actor_user_id: uuid.UUID
    ) -> LabSample:
        smp = (
            await session.execute(select(LabSample).where(LabSample.id == payload.sample_id))
        ).scalar_one_or_none()
        if smp is None:
            raise NotFoundError("Lab sample not found")

        order = (
            await session.execute(select(LabOrder).where(LabOrder.id == smp.lab_order_id))
        ).scalar_one()
        now = datetime.now(timezone.utc)

        if payload.action == "collect":
            smp.status = "collected"
            smp.collected_at = now
            if order.status == "ordered":
                order.status = "collected"
                order.collected_at = now
                order.collected_by = actor_user_id
        elif payload.action == "receive":
            smp.status = "processed"
            if order.status in ("ordered", "collected"):
                order.status = "received_in_lab"
                order.received_at = now
        elif payload.action == "reject":
            if not payload.rejection_reason:
                raise DomainValidationError("Rejection reason is required")
            smp.status = "rejected"
            smp.rejection_reason = payload.rejection_reason

        smp.updated_by = actor_user_id
        order.updated_by = actor_user_id
        await session.commit()
        await session.refresh(smp)
        return smp

    @staticmethod
    async def enter_manual_results(
        session: AsyncSession,
        *,
        lab_order_id: uuid.UUID,
        entries: list[LabResultEntryInput],
        actor_user_id: uuid.UUID,
    ) -> list[LabResult]:
        order = (
            await session.execute(select(LabOrder).where(LabOrder.id == lab_order_id))
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError("Lab order not found")

        patient = (
            await session.execute(select(Patient).where(Patient.id == order.patient_id))
        ).scalar_one()

        updated: list[LabResult] = []
        for entry in entries:
            res = (
                await session.execute(
                    select(LabResult).where(
                        LabResult.lab_order_id == lab_order_id,
                        LabResult.lab_test_id == entry.lab_test_id,
                    )
                )
            ).scalar_one_or_none()
            test = (
                await session.execute(select(LabTest).where(LabTest.id == entry.lab_test_id))
            ).scalar_one_or_none()
            if test is None:
                raise NotFoundError(f"Lab test '{entry.lab_test_id}' not found")

            num_val = parse_decimal_or_none(entry.raw_value)
            flag, _ = await ReferenceRangeEvaluator.evaluate_flag(
                session, lab_test_id=test.id, patient=patient, numeric_value=num_val
            )

            if res is None:
                res = LabResult(
                    lab_order_id=lab_order_id,
                    lab_test_id=test.id,
                    raw_value=entry.raw_value,
                    numeric_value=num_val,
                    unit=test.unit,
                    flag=flag,
                    source="manual",
                    comments=entry.comments,
                    created_by=actor_user_id,
                    updated_by=actor_user_id,
                )
                session.add(res)
            else:
                res.raw_value = entry.raw_value
                res.numeric_value = num_val
                res.flag = flag
                res.source = "manual"
                res.comments = entry.comments
                res.updated_by = actor_user_id
            updated.append(res)

        if order.status in ("ordered", "collected", "received_in_lab"):
            order.status = "in_progress"
        order.updated_by = actor_user_id
        await session.commit()
        for r in updated:
            await session.refresh(r)
        return updated

    @staticmethod
    async def verify_lab_order(
        session: AsyncSession, *, lab_order_id: uuid.UUID, actor_user_id: uuid.UUID
    ) -> LabOrder:
        order = (
            await session.execute(select(LabOrder).where(LabOrder.id == lab_order_id))
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError("Lab order not found")

        results = list(
            (await session.execute(select(LabResult).where(LabResult.lab_order_id == lab_order_id)))
            .scalars()
            .all()
        )
        if not results or all(not r.raw_value for r in results):
            raise DomainValidationError("Cannot verify lab order with no entered results")

        now = datetime.now(timezone.utc)
        for r in results:
            if r.raw_value:
                r.is_verified = True
                r.verified_by = actor_user_id
                r.verified_at = now
                r.updated_by = actor_user_id

        order.status = "verified"
        order.verified_by = actor_user_id
        order.verified_at = now
        order.updated_by = actor_user_id

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="VERIFY_LAB_ORDER",
            schema_name="lis",
            table_name="lab_orders",
            record_id=order.id,
            new_values={"lab_no": order.lab_no, "verified_results": len(results)},
        )
        await session.commit()
        await session.refresh(order)
        return order

    @staticmethod
    async def get_printable_report_data(
        session: AsyncSession, *, lab_order_id: uuid.UUID
    ) -> dict[str, Any]:
        order = (
            await session.execute(select(LabOrder).where(LabOrder.id == lab_order_id))
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError("Lab order not found")

        patient = (
            await session.execute(select(Patient).where(Patient.id == order.patient_id))
        ).scalar_one()
        results = list(
            (await session.execute(select(LabResult).where(LabResult.lab_order_id == order.id)))
            .scalars()
            .all()
        )
        items: list[dict[str, Any]] = []
        for r in results:
            test = (
                await session.execute(select(LabTest).where(LabTest.id == r.lab_test_id))
            ).scalar_one()
            _, ref = await ReferenceRangeEvaluator.evaluate_flag(
                session, lab_test_id=test.id, patient=patient, numeric_value=r.numeric_value
            )
            ref_display = ""
            if ref:
                if ref.text_normal:
                    ref_display = ref.text_normal
                elif ref.low_normal is not None or ref.high_normal is not None:
                    ref_display = f"{ref.low_normal or ''} - {ref.high_normal or ''}".strip(" -")
            items.append(
                {
                    "test_code": test.test_code,
                    "name_en": test.name_en,
                    "name_ar": test.name_ar,
                    "value": r.raw_value,
                    "unit": r.unit or test.unit,
                    "flag": r.flag,
                    "reference_range": ref_display,
                    "is_verified": r.is_verified,
                    "source": r.source,
                }
            )
        return {
            "lab_no": order.lab_no,
            "status": order.status,
            "priority": order.priority,
            "collected_at": order.collected_at,
            "verified_at": order.verified_at,
            "patient": {
                "mrn": patient.mrn,
                "full_name_en": patient.full_name_en,
                "full_name_ar": patient.full_name_ar,
                "gender": patient.gender,
                "date_of_birth": str(patient.date_of_birth),
            },
            "results": items,
        }


class AnalyzerAdminService:
    """Admin APIs for configuring Lab Analyzers and UI-driven Test Code Mappings."""

    @staticmethod
    async def create_analyzer(
        session: AsyncSession, *, payload: AnalyzerCreate, actor_user_id: uuid.UUID
    ) -> Analyzer:
        dup = (
            await session.execute(select(Analyzer).where(Analyzer.code == payload.code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Analyzer code '{payload.code}' already exists")

        service_user_id = payload.service_user_id
        if service_user_id is None:
            svc_user = (
                await session.execute(
                    select(User).where(User.is_service_account.is_(True), User.is_active.is_(True))
                )
            ).scalars().first()
            if svc_user is None:
                raise NotFoundError("No active LIS service user found; provide service_user_id")
            service_user_id = svc_user.id

        data = payload.model_dump(exclude={"service_user_id"})
        analyzer = Analyzer(
            **data,
            service_user_id=service_user_id,
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        session.add(analyzer)
        await session.flush()
        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="CREATE_ANALYZER",
            schema_name="lis",
            table_name="analyzers",
            record_id=analyzer.id,
            new_values={"code": analyzer.code, "protocol": analyzer.protocol, "port": analyzer.listen_port},
        )
        await session.commit()
        await session.refresh(analyzer)
        return analyzer

    @staticmethod
    async def replace_mappings(
        session: AsyncSession,
        *,
        analyzer_id: uuid.UUID,
        mappings: list[AnalyzerMappingInput],
        actor_user_id: uuid.UUID,
    ) -> list[AnalyzerTestMapping]:
        analyzer = (
            await session.execute(select(Analyzer).where(Analyzer.id == analyzer_id))
        ).scalar_one_or_none()
        if analyzer is None:
            raise NotFoundError("Analyzer not found")

        existing = list(
            (
                await session.execute(
                    select(AnalyzerTestMapping).where(
                        AnalyzerTestMapping.analyzer_id == analyzer_id
                    )
                )
            )
            .scalars()
            .all()
        )
        for row in existing:
            await session.delete(row)
        await session.flush()

        created: list[AnalyzerTestMapping] = []
        for item in mappings:
            m = AnalyzerTestMapping(
                analyzer_id=analyzer_id,
                device_test_code=item.device_test_code,
                lab_test_id=item.lab_test_id,
                multiplier=item.multiplier,
                unit_override=item.unit_override,
                is_active=item.is_active,
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            session.add(m)
            created.append(m)

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="UPDATE_ANALYZER_MAPPINGS",
            schema_name="lis",
            table_name="analyzer_test_mappings",
            record_id=analyzer_id,
            new_values={"mapping_count": len(created)},
        )
        await session.commit()
        for row in created:
            await session.refresh(row)
        return created
