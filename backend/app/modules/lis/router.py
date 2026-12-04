from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core_infra.database import get_db_session
from app.lis_worker.processor import DeviceMessageProcessor
from app.modules.core.dependencies import require_app_mode, require_permissions
from app.modules.core.models import User
from app.modules.lis.models import (
    Analyzer,
    AnalyzerTestMapping,
    DeviceMessage,
    LabOrder,
    LabResult,
    LabTest,
    SpecimenType,
    TestCategory,
)
from app.modules.lis.schemas import (
    AnalyzerCreate,
    AnalyzerMappingInput,
    AnalyzerMappingOut,
    AnalyzerOut,
    DeviceMessageOut,
    LabOrderCreate,
    LabOrderOut,
    LabResultEntryInput,
    LabResultOut,
    LabSampleOut,
    LabTestCreate,
    LabTestOut,
    SampleCollectInput,
    SpecimenTypeCreate,
    SpecimenTypeOut,
    TestCategoryCreate,
    TestCategoryOut,
)
from app.modules.lis.services import AnalyzerAdminService, LisService

lis_router = APIRouter(
    prefix="/lis",
    tags=["Laboratory (LIS & Devices)"],
    dependencies=[Depends(require_app_mode("his"))],
)


@lis_router.get(
    "/categories",
    response_model=list[TestCategoryOut],
    dependencies=[Depends(require_permissions("lis.order.read"))],
)
async def list_categories(session: AsyncSession = Depends(get_db_session)) -> list[TestCategoryOut]:
    rows = (await session.execute(select(TestCategory).order_by(TestCategory.code))).scalars().all()
    return [TestCategoryOut.model_validate(r) for r in rows]


@lis_router.post("/categories", response_model=TestCategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: TestCategoryCreate,
    current_user: User = Depends(require_permissions("lis.device.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> TestCategoryOut:
    row = await LisService.create_category(session, payload=payload, actor_user_id=current_user.id)
    return TestCategoryOut.model_validate(row)


@lis_router.get(
    "/specimen-types",
    response_model=list[SpecimenTypeOut],
    dependencies=[Depends(require_permissions("lis.order.read"))],
)
async def list_specimen_types(session: AsyncSession = Depends(get_db_session)) -> list[SpecimenTypeOut]:
    rows = (await session.execute(select(SpecimenType).order_by(SpecimenType.code))).scalars().all()
    return [SpecimenTypeOut.model_validate(r) for r in rows]


@lis_router.post("/specimen-types", response_model=SpecimenTypeOut, status_code=status.HTTP_201_CREATED)
async def create_specimen_type(
    payload: SpecimenTypeCreate,
    current_user: User = Depends(require_permissions("lis.device.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> SpecimenTypeOut:
    row = await LisService.create_specimen_type(
        session, payload=payload, actor_user_id=current_user.id
    )
    return SpecimenTypeOut.model_validate(row)


@lis_router.get(
    "/tests",
    response_model=list[LabTestOut],
    dependencies=[Depends(require_permissions("lis.order.read"))],
)
async def list_lab_tests(session: AsyncSession = Depends(get_db_session)) -> list[LabTestOut]:
    rows = (
        await session.execute(select(LabTest).where(LabTest.deleted_at.is_(None)).order_by(LabTest.test_code))
    ).scalars().all()
    return [LabTestOut.model_validate(r) for r in rows]


@lis_router.post("/tests", response_model=LabTestOut, status_code=status.HTTP_201_CREATED)
async def create_lab_test(
    payload: LabTestCreate,
    current_user: User = Depends(require_permissions("lis.device.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> LabTestOut:
    row = await LisService.create_lab_test(session, payload=payload, actor_user_id=current_user.id)
    return LabTestOut.model_validate(row)


@lis_router.get(
    "/orders",
    response_model=list[LabOrderOut],
    dependencies=[Depends(require_permissions("lis.order.read"))],
)
async def list_lab_orders(
    status_filter: str | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[LabOrderOut]:
    stmt = select(LabOrder)
    if status_filter:
        stmt = stmt.where(LabOrder.status == status_filter)
    rows = (await session.execute(stmt.order_by(LabOrder.created_at.desc()))).scalars().all()
    return [LabOrderOut.model_validate(r) for r in rows]


@lis_router.post("/orders", response_model=dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_lab_order(
    payload: LabOrderCreate,
    current_user: User = Depends(require_permissions("lis.sample.collect")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    order, samples, results = await LisService.create_lab_order(
        session, payload=payload, actor_user_id=current_user.id
    )
    return {
        "order": LabOrderOut.model_validate(order),
        "samples": [LabSampleOut.model_validate(s) for s in samples],
        "results": [LabResultOut.model_validate(r) for r in results],
    }


@lis_router.post("/samples/status", response_model=LabSampleOut)
async def update_sample_status(
    payload: SampleCollectInput,
    current_user: User = Depends(require_permissions("lis.sample.collect")),
    session: AsyncSession = Depends(get_db_session),
) -> LabSampleOut:
    smp = await LisService.update_sample_status(
        session, payload=payload, actor_user_id=current_user.id
    )
    return LabSampleOut.model_validate(smp)


@lis_router.get(
    "/orders/{lab_order_id}/results",
    response_model=list[LabResultOut],
    dependencies=[Depends(require_permissions("lis.order.read"))],
)
async def get_order_results(
    lab_order_id: uuid.UUID, session: AsyncSession = Depends(get_db_session)
) -> list[LabResultOut]:
    rows = (
        await session.execute(select(LabResult).where(LabResult.lab_order_id == lab_order_id))
    ).scalars().all()
    return [LabResultOut.model_validate(r) for r in rows]


@lis_router.post("/orders/{lab_order_id}/results", response_model=list[LabResultOut])
async def enter_manual_results(
    lab_order_id: uuid.UUID,
    entries: list[LabResultEntryInput],
    current_user: User = Depends(require_permissions("lis.result.enter")),
    session: AsyncSession = Depends(get_db_session),
) -> list[LabResultOut]:
    rows = await LisService.enter_manual_results(
        session, lab_order_id=lab_order_id, entries=entries, actor_user_id=current_user.id
    )
    return [LabResultOut.model_validate(r) for r in rows]


@lis_router.post("/orders/{lab_order_id}/verify", response_model=LabOrderOut)
async def verify_lab_order(
    lab_order_id: uuid.UUID,
    current_user: User = Depends(require_permissions("lis.result.verify")),
    session: AsyncSession = Depends(get_db_session),
) -> LabOrderOut:
    order = await LisService.verify_lab_order(
        session, lab_order_id=lab_order_id, actor_user_id=current_user.id
    )
    return LabOrderOut.model_validate(order)


@lis_router.get(
    "/orders/{lab_order_id}/report",
    response_model=dict[str, Any],
    dependencies=[Depends(require_permissions("lis.order.read"))],
)
async def get_lab_report(
    lab_order_id: uuid.UUID, session: AsyncSession = Depends(get_db_session)
) -> dict[str, Any]:
    return await LisService.get_printable_report_data(session, lab_order_id=lab_order_id)


# ------------------------------------------------------------------------------
# Lab Device Integration Admin (Analyzers, UI Test Code Mappings & Raw Monitor)
# ------------------------------------------------------------------------------


@lis_router.get(
    "/analyzers",
    response_model=list[AnalyzerOut],
    dependencies=[Depends(require_permissions("lis.device.manage"))],
)
async def list_analyzers(session: AsyncSession = Depends(get_db_session)) -> list[AnalyzerOut]:
    rows = (
        await session.execute(
            select(Analyzer).where(Analyzer.deleted_at.is_(None)).order_by(Analyzer.code)
        )
    ).scalars().all()
    return [AnalyzerOut.model_validate(r) for r in rows]


@lis_router.post("/analyzers", response_model=AnalyzerOut, status_code=status.HTTP_201_CREATED)
async def create_analyzer(
    payload: AnalyzerCreate,
    current_user: User = Depends(require_permissions("lis.device.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> AnalyzerOut:
    row = await AnalyzerAdminService.create_analyzer(
        session, payload=payload, actor_user_id=current_user.id
    )
    return AnalyzerOut.model_validate(row)


@lis_router.get(
    "/analyzers/{analyzer_id}/mappings",
    response_model=list[AnalyzerMappingOut],
    dependencies=[Depends(require_permissions("lis.device.manage"))],
)
async def list_analyzer_mappings(
    analyzer_id: uuid.UUID, session: AsyncSession = Depends(get_db_session)
) -> list[AnalyzerMappingOut]:
    rows = (
        await session.execute(
            select(AnalyzerTestMapping).where(AnalyzerTestMapping.analyzer_id == analyzer_id)
        )
    ).scalars().all()
    return [AnalyzerMappingOut.model_validate(r) for r in rows]


@lis_router.put("/analyzers/{analyzer_id}/mappings", response_model=list[AnalyzerMappingOut])
async def replace_analyzer_mappings(
    analyzer_id: uuid.UUID,
    mappings: list[AnalyzerMappingInput],
    current_user: User = Depends(require_permissions("lis.device.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> list[AnalyzerMappingOut]:
    rows = await AnalyzerAdminService.replace_mappings(
        session, analyzer_id=analyzer_id, mappings=mappings, actor_user_id=current_user.id
    )
    return [AnalyzerMappingOut.model_validate(r) for r in rows]


@lis_router.get(
    "/device-messages",
    response_model=list[DeviceMessageOut],
    dependencies=[Depends(require_permissions("lis.device.manage"))],
)
async def list_device_messages(
    analyzer_id: uuid.UUID | None = None,
    parse_status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db_session),
) -> list[DeviceMessageOut]:
    stmt = select(DeviceMessage)
    if analyzer_id:
        stmt = stmt.where(DeviceMessage.analyzer_id == analyzer_id)
    if parse_status:
        stmt = stmt.where(DeviceMessage.parse_status == parse_status)
    rows = (
        await session.execute(stmt.order_by(DeviceMessage.received_at.desc()).limit(limit))
    ).scalars().all()
    return [DeviceMessageOut.model_validate(r) for r in rows]


@lis_router.post(
    "/device-messages/{message_id}/retry",
    response_model=DeviceMessageOut,
    dependencies=[Depends(require_permissions("lis.device.manage"))],
)
async def retry_device_message(
    message_id: uuid.UUID, session: AsyncSession = Depends(get_db_session)
) -> DeviceMessageOut:
    msg, _ = await DeviceMessageProcessor.retry_device_message(session, message_id=message_id)
    return DeviceMessageOut.model_validate(msg)
