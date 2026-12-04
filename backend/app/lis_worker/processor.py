from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.lis_worker.parsers.registry import get_parser
from app.modules.his.models import Patient
from app.modules.lis.models import (
    Analyzer,
    AnalyzerTestMapping,
    DeviceMessage,
    LabOrder,
    LabResult,
    LabSample,
    LabTest,
)
from app.modules.lis.services import ReferenceRangeEvaluator, parse_decimal_or_none
from app.shared.exceptions import NotFoundError

logger = logging.getLogger(__name__)


class DeviceMessageProcessor:
    """Persists raw analyzer telemetry and maps observations using strictly parameterized queries.

    Guarantees:
    - Zero SQL injection (all queries use bound SQLAlchemy ORM parameters)
    - Zero hardcoded user or test IDs (dynamically resolves AnalyzerTestMapping + service_user_id)
    - Retriable error/unmatched queue in `lis.device_messages`
    """

    @staticmethod
    async def process_raw_payload(
        session: AsyncSession,
        *,
        analyzer: Analyzer,
        raw_payload: bytes | str,
        direction: str = "inbound",
        existing_message: DeviceMessage | None = None,
    ) -> tuple[DeviceMessage, list[LabResult]]:
        raw_text = (
            raw_payload.decode(analyzer.encoding, errors="replace")
            if isinstance(raw_payload, bytes)
            else raw_payload
        )
        if existing_message is None:
            msg = DeviceMessage(
                analyzer_id=analyzer.id,
                direction=direction,
                raw_payload=raw_text,
                protocol_detected=analyzer.protocol,
                parse_status="received",
                created_by=analyzer.service_user_id,
                updated_by=analyzer.service_user_id,
            )
            session.add(msg)
            await session.flush()
        else:
            msg = existing_message
            msg.retry_count += 1
            msg.updated_by = analyzer.service_user_id

        parser = get_parser(analyzer.protocol)
        try:
            parsed_messages = parser.parse(raw_payload)
        except Exception as exc:
            msg.parse_status = "error"
            msg.error_detail = str(exc)
            msg.processed_at = datetime.now(timezone.utc)
            await session.commit()
            return msg, []

        if not parsed_messages:
            msg.parse_status = "error"
            msg.error_detail = "No observations or sample ID could be parsed from payload"
            msg.processed_at = datetime.now(timezone.utc)
            await session.commit()
            return msg, []

        saved_results: list[LabResult] = []
        unmatched_samples: list[str] = []
        unmapped_codes: list[str] = []

        # Preload active test code mappings for this analyzer
        mapping_rows = list(
            (
                await session.execute(
                    select(AnalyzerTestMapping).where(
                        AnalyzerTestMapping.analyzer_id == analyzer.id,
                        AnalyzerTestMapping.is_active.is_(True),
                        AnalyzerTestMapping.deleted_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        mappings_by_code = {m.device_test_code.upper(): m for m in mapping_rows}

        for parsed in parsed_messages:
            msg.parsed_sample_id = parsed.sample_id
            order, sample = await DeviceMessageProcessor._find_order_and_sample(
                session, sample_identifier=parsed.sample_id
            )
            if order is None:
                unmatched_samples.append(parsed.sample_id)
                continue

            patient = (
                await session.execute(select(Patient).where(Patient.id == order.patient_id))
            ).scalar_one()

            for obs in parsed.observations:
                mapping = mappings_by_code.get(obs.device_test_code.upper())
                if mapping is None:
                    unmapped_codes.append(obs.device_test_code)
                    continue

                test = (
                    await session.execute(select(LabTest).where(LabTest.id == mapping.lab_test_id))
                ).scalar_one()

                raw_num = parse_decimal_or_none(obs.value)
                scaled_num = (raw_num * mapping.multiplier) if raw_num is not None else None
                display_val = (
                    str(scaled_num.normalize())
                    if scaled_num is not None and mapping.multiplier != Decimal("1")
                    else obs.value
                )
                unit = mapping.unit_override or obs.unit or test.unit
                flag, _ = await ReferenceRangeEvaluator.evaluate_flag(
                    session, lab_test_id=test.id, patient=patient, numeric_value=scaled_num
                )

                existing_res = (
                    await session.execute(
                        select(LabResult).where(
                            LabResult.lab_order_id == order.id,
                            LabResult.lab_test_id == test.id,
                        )
                    )
                ).scalar_one_or_none()

                if existing_res is None:
                    res = LabResult(
                        lab_order_id=order.id,
                        lab_test_id=test.id,
                        sample_id=sample.id if sample else None,
                        raw_value=display_val,
                        numeric_value=scaled_num,
                        unit=unit,
                        flag=flag,
                        source="analyzer",
                        device_id=analyzer.id,
                        device_message_id=msg.id,
                        created_by=analyzer.service_user_id,
                        updated_by=analyzer.service_user_id,
                    )
                    session.add(res)
                else:
                    res = existing_res
                    if not res.raw_value:
                        res.created_by = analyzer.service_user_id
                    res.raw_value = display_val
                    res.numeric_value = scaled_num
                    res.unit = unit
                    res.flag = flag
                    res.source = "analyzer"
                    res.device_id = analyzer.id
                    res.device_message_id = msg.id
                    res.sample_id = sample.id if sample else res.sample_id
                    res.updated_by = analyzer.service_user_id
                saved_results.append(res)

            if order.status in ("ordered", "collected", "received_in_lab"):
                order.status = "in_progress"
                order.updated_by = analyzer.service_user_id

        analyzer.last_heartbeat_at = datetime.now(timezone.utc)
        analyzer.connection_status = "connected"
        msg.processed_at = datetime.now(timezone.utc)

        if unmatched_samples:
            msg.parse_status = "unmatched_sample"
            msg.error_detail = f"Unmatched sample IDs: {', '.join(sorted(set(unmatched_samples)))}"
        elif unmapped_codes:
            msg.parse_status = "unmapped_codes"
            msg.error_detail = f"Unmapped device codes: {', '.join(sorted(set(unmapped_codes)))}"
        else:
            msg.parse_status = "matched"
            msg.error_detail = None

        await session.commit()
        return msg, saved_results

    @staticmethod
    async def _find_order_and_sample(
        session: AsyncSession, *, sample_identifier: str
    ) -> tuple[LabOrder | None, LabSample | None]:
        """Dynamically locate LabSample by barcode or LabOrder by lab_no (parameterized)."""
        sample = (
            await session.execute(
                select(LabSample).where(LabSample.sample_barcode == sample_identifier)
            )
        ).scalar_one_or_none()
        if sample is not None:
            order = (
                await session.execute(select(LabOrder).where(LabOrder.id == sample.lab_order_id))
            ).scalar_one_or_none()
            return order, sample

        order = (
            await session.execute(select(LabOrder).where(LabOrder.lab_no == sample_identifier))
        ).scalar_one_or_none()
        if order is not None:
            first_sample = (
                await session.execute(
                    select(LabSample).where(LabSample.lab_order_id == order.id)
                )
            ).scalars().first()
            return order, first_sample

        return None, None

    @staticmethod
    async def retry_device_message(
        session: AsyncSession, *, message_id: uuid.UUID
    ) -> tuple[DeviceMessage, list[LabResult]]:
        msg = (
            await session.execute(select(DeviceMessage).where(DeviceMessage.id == message_id))
        ).scalar_one_or_none()
        if msg is None:
            raise NotFoundError("Device message not found")
        analyzer = (
            await session.execute(select(Analyzer).where(Analyzer.id == msg.analyzer_id))
        ).scalar_one()
        return await DeviceMessageProcessor.process_raw_payload(
            session,
            analyzer=analyzer,
            raw_payload=msg.raw_payload,
            existing_message=msg,
        )
