from __future__ import annotations

import uuid
from datetime import date

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.lis_worker.parsers.astm import (
    ETX,
    STX,
    AstmE1394Parser,
    compute_astm_checksum,
)
from app.lis_worker.parsers.custom_analyzers import (
    EMD22Parser,
    MindrayBC3000Parser,
    MindrayBS200Parser,
    SysmexXP300Parser,
    ZybioZ3Parser,
)
from app.lis_worker.parsers.hl7 import HL7v2Parser, wrap_mllp
from app.lis_worker.processor import DeviceMessageProcessor
from app.lis_worker.runner import LisDeviceWorker
from app.modules.core.models import Branch
from app.modules.his.models import Patient
from app.modules.lis.models import Analyzer, DeviceMessage, SpecimenType


def test_hl7_oru_r01_and_oul_r22_parsers() -> None:
    parser = HL7v2Parser()

    # Mindray BC-6800 ORU^R01 over MLLP
    oru_text = (
        "MSH|^~\\&|BC-6800|MINDRAY|SAITECH|HOSP|20261203120000||ORU^R01|MSG1001|P|2.3.1\r"
        "PID|1||MRN-000001\r"
        "OBR|1|LAB-000001|LAB-000001|CBC\r"
        "OBX|1|NM|WBC^White Blood Cell^LN||11.8|10^3/uL|4.0-10.0|H|||F\r"
        "OBX|2|NM|HGB^Hemoglobin^LN||13.5|g/dL|12.0-16.0|N|||F\r"
    )
    msgs = parser.parse(wrap_mllp(oru_text))
    assert len(msgs) == 1
    assert msgs[0].sample_id == "LAB-000001"
    assert len(msgs[0].observations) == 2
    assert msgs[0].observations[0].device_test_code == "WBC"
    assert msgs[0].observations[0].value == "11.8"
    ack = parser.build_ack(msgs)
    assert ack is not None and b"MSA|AA|MSG1001" in ack

    # OUL^R22 (MG2000) with SPM-2 specimen ID
    oul_text = (
        "MSH|^~\\&|MG2000|MINDRAY|SAITECH|HOSP|20261203121000||OUL^R22|MSG1002|P|2.5\r"
        "SPM|1|SMP-000001||SER\r"
        "OBX|1|NM|CRP^C-Reactive Protein||42.5|mg/L\r"
    )
    oul_msgs = parser.parse(oul_text)
    assert len(oul_msgs) == 1
    assert oul_msgs[0].sample_id == "SMP-000001"
    assert oul_msgs[0].observations[0].device_test_code == "CRP"
    assert oul_msgs[0].observations[0].value == "42.5"


def test_astm_e1394_and_checksum_validation() -> None:
    astm_body = (
        "H|\\^&|||Cobas_e411^1.0|||||||P|1\r"
        "P|1||MRN-000001\r"
        "O|1|SMP-000002||^^^TSH\r"
        "R|1|^^^TSH^1|2.45|uIU/mL|0.27-4.20|N\r"
        "R|2|^^^FT4^1|1.32|ng/dL|0.93-1.70|N\r"
        "L|1|N\r"
    )
    frame_inner = b"1" + astm_body.encode("ascii") + ETX
    cs = compute_astm_checksum(frame_inner).encode("ascii")
    framed = STX + frame_inner + cs + b"\r\n"

    parser = AstmE1394Parser()
    msgs = parser.parse(framed)
    assert len(msgs) == 1
    assert msgs[0].sample_id == "SMP-000002"
    assert [(o.device_test_code, o.value) for o in msgs[0].observations] == [
        ("TSH", "2.45"),
        ("FT4", "1.32"),
    ]

    # Verify tampered checksum raises ValueError
    tampered = STX + frame_inner + b"FF" + b"\r\n"
    try:
        parser.parse(tampered)
        raise AssertionError("Expected checksum mismatch error")
    except ValueError as exc:
        assert "checksum mismatch" in str(exc).lower()


def test_custom_and_legacy_analyzer_parsers() -> None:
    # 1. Sysmex XP-300 D1U fixed-width frame
    # D1U(3) + Date(8) + Time(4) + SampleNo(15) + WBC(5)*0.1 + RBC(5)*0.01 + HGB(5)*0.1
    d1u = "D1U202612031200" + "00000SMP-000005" + "00084" + "00490" + "00145"
    xp_msgs = SysmexXP300Parser().parse(d1u)
    assert len(xp_msgs) == 1
    assert xp_msgs[0].sample_id == "SMP-000005"
    assert xp_msgs[0].observations[0].device_test_code == "WBC"
    assert xp_msgs[0].observations[0].value == "8.4"

    # 2. Mindray BC-3000 Plus KV stream
    bc3000 = "\x02ID=LAB-000003;WBC=9.1;PLT=260;MPV=9.4\x03"
    bc_msgs = MindrayBC3000Parser().parse(bc3000)
    assert bc_msgs[0].sample_id == "LAB-000003"
    assert len(bc_msgs[0].observations) == 3

    # 3. Mindray BS-200 Chemistry
    bs200 = "SAMPLE=SMP-000009|GLU=112|CREA=0.95|ALT=28"
    bs_msgs = MindrayBS200Parser().parse(bs200)
    assert bs_msgs[0].sample_id == "SMP-000009"
    assert bs_msgs[0].observations[0].device_test_code == "GLU"

    # 4. Zybio Z3
    zybio = "ID:LAB-000010;WBC:6.7;RBC:4.50;HGB:13.8"
    zy_msgs = ZybioZ3Parser().parse(zybio)
    assert zy_msgs[0].sample_id == "LAB-000010"
    assert len(zy_msgs[0].observations) == 3

    # 5. EMD22 CSV
    emd22 = "SMP-000011,NA,140,mmol/L\nSMP-000011,K,4.2,mmol/L\n"
    emd_msgs = EMD22Parser().parse(emd22)
    assert emd_msgs[0].sample_id == "SMP-000011"
    assert len(emd_msgs[0].observations) == 2


async def test_lis_end_to_end_mapping_flagging_sqli_and_retry(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "TestAdminPassword@123"},
    )
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}
    branch = (await db_session.execute(select(Branch).where(Branch.code == "MAIN"))).scalar_one()

    # Create a patient
    patient = Patient(
        mrn="MRN-000001",
        branch_id=branch.id,
        full_name_en="Sara Patient",
        full_name_ar="سارة مريضة",
        gender="F",
        date_of_birth=date(1995, 5, 10),
    )
    db_session.add(patient)
    await db_session.commit()

    edta_spec = (
        await db_session.execute(select(SpecimenType).where(SpecimenType.code == "EDTA_BLOOD"))
    ).scalar_one()

    # Create Lab Tests with age/gender reference ranges
    wbc_res = await client.post(
        "/api/v1/lis/tests",
        headers=headers,
        json={
            "test_code": "CBC-WBC",
            "specimen_type_id": str(edta_spec.id),
            "name_en": "White Blood Cell Count",
            "name_ar": "كريات الدم البيضاء",
            "unit": "10^3/uL",
            "reference_ranges": [
                {
                    "gender": "ALL",
                    "age_min_days": 0,
                    "age_max_days": 45000,
                    "low_normal": "4.0",
                    "high_normal": "10.0",
                    "critical_low": "1.5",
                    "critical_high": "30.0",
                }
            ],
        },
    )
    assert wbc_res.status_code == 201
    wbc_id = wbc_res.json()["id"]

    mpv_res = await client.post(
        "/api/v1/lis/tests",
        headers=headers,
        json={
            "test_code": "CBC-MPV",
            "specimen_type_id": str(edta_spec.id),
            "name_en": "Mean Platelet Volume",
            "name_ar": "متوسط حجم الصفائح",
            "unit": "fL",
            "reference_ranges": [
                {"gender": "ALL", "low_normal": "7.5", "high_normal": "11.5"}
            ],
        },
    )
    assert mpv_res.status_code == 201
    mpv_id = mpv_res.json()["id"]

    # Create Lab Order (generates LAB-000001 & SMP-000001)
    order_res = await client.post(
        "/api/v1/lis/orders",
        headers=headers,
        json={
            "branch_id": str(branch.id),
            "patient_id": str(patient.id),
            "priority": "urgent",
            "test_ids": [wbc_id, mpv_id],
        },
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["order"]["id"]
    lab_no = order_res.json()["order"]["lab_no"]
    sample_id = order_res.json()["samples"][0]["id"]
    sample_barcode = order_res.json()["samples"][0]["sample_barcode"]
    assert lab_no == "LAB-000001"
    assert sample_barcode == "SMP-000001"

    # Collect sample
    col_res = await client.post(
        "/api/v1/lis/samples/status",
        headers=headers,
        json={"sample_id": sample_id, "action": "collect"},
    )
    assert col_res.status_code == 200
    assert col_res.json()["status"] == "collected"

    # Configure Analyzer + map ONLY WBC initially (leave MPV unmapped to test retry queue!)
    az_res = await client.post(
        "/api/v1/lis/analyzers",
        headers=headers,
        json={
            "code": "MINDRAY_BC6800_1",
            "name": "Mindray BC-6800 Main Lab",
            "manufacturer": "Mindray",
            "model": "BC-6800",
            "protocol": "HL7_MLLP",
            "transport": "tcp_server",
            "listen_port": 5100,
        },
    )
    assert az_res.status_code == 201
    az_id = az_res.json()["id"]

    map_res = await client.put(
        f"/api/v1/lis/analyzers/{az_id}/mappings",
        headers=headers,
        json=[{"device_test_code": "WBC", "lab_test_id": wbc_id, "multiplier": "1"}],
    )
    assert map_res.status_code == 200

    analyzer = (await db_session.execute(select(Analyzer).where(Analyzer.id == uuid.UUID(az_id)))).scalar_one()

    # 1. SQL injection payload inside sample_id must NOT crash or execute SQL
    sqli_hl7 = (
        "MSH|^~\\&|BC-6800|LAB|SAITECH|HOSP|20261203130000||ORU^R01|999|P|2.3.1\r"
        "OBR|1|LAB-000001'; DROP TABLE lis.lab_results;--||CBC\r"
        "OBX|1|NM|WBC||5.5|10^3/uL\r"
    )
    sqli_msg, _ = await DeviceMessageProcessor.process_raw_payload(
        db_session, analyzer=analyzer, raw_payload=sqli_hl7
    )
    assert sqli_msg.parse_status == "unmatched_sample"

    # 2. Valid MLLP message with critical high WBC (35.0 -> HH) and unmapped MPV (9.8)
    valid_hl7 = wrap_mllp(
        f"MSH|^~\\&|BC-6800|LAB|SAITECH|HOSP|20261203130500||ORU^R01|1001|P|2.3.1\r"
        f"OBR|1|{sample_barcode}||{lab_no}\r"
        "OBX|1|NM|WBC||35.0|10^3/uL\r"
        "OBX|2|NM|MPV||9.8|fL\r"
    )
    msg, saved = await DeviceMessageProcessor.process_raw_payload(
        db_session, analyzer=analyzer, raw_payload=valid_hl7
    )
    assert msg.parse_status == "unmapped_codes"
    assert "MPV" in (msg.error_detail or "")
    assert len(saved) == 1
    assert saved[0].flag == "HH"
    assert saved[0].created_by == analyzer.service_user_id

    # Admin adds MPV mapping via UI API & retries the failed message
    map_res_2 = await client.put(
        f"/api/v1/lis/analyzers/{az_id}/mappings",
        headers=headers,
        json=[
            {"device_test_code": "WBC", "lab_test_id": wbc_id, "multiplier": "1"},
            {"device_test_code": "MPV", "lab_test_id": mpv_id, "multiplier": "1"},
        ],
    )
    assert map_res_2.status_code == 200

    retry_res = await client.post(
        f"/api/v1/lis/device-messages/{msg.id}/retry",
        headers=headers,
    )
    assert retry_res.status_code == 200
    assert retry_res.json()["parse_status"] == "matched"
    assert retry_res.json()["retry_count"] == 1

    # Verify results & printable A4 report
    verify_res = await client.post(
        f"/api/v1/lis/orders/{order_id}/verify",
        headers=headers,
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["status"] == "verified"

    report_res = await client.get(
        f"/api/v1/lis/orders/{order_id}/report",
        headers=headers,
    )
    assert report_res.status_code == 200
    report = report_res.json()
    assert report["lab_no"] == "LAB-000001"
    by_code = {r["test_code"]: r for r in report["results"]}
    assert by_code["CBC-WBC"]["flag"] == "HH"
    assert by_code["CBC-MPV"]["value"] == "9.8"
    assert by_code["CBC-MPV"]["flag"] == "N"


async def test_lis_worker_tcp_mllp_socket_exchange() -> None:
    """Verify real TCP socket MLLP framing -> HL7 parse -> MLLP ACK return via LisDeviceWorker."""
    import asyncio
    from unittest.mock import AsyncMock, patch

    worker = LisDeviceWorker()
    fake_analyzer = Analyzer(
        id=uuid.uuid4(),
        code="TCP_AZ",
        name="TCP BC-6800",
        manufacturer="Mindray",
        model="BC-6800",
        service_user_id=uuid.uuid4(),
        protocol="HL7_MLLP",
        transport="tcp_server",
        listen_port=0,
        encoding="utf-8",
    )

    class _FakeExecResult:
        def scalar_one_or_none(self):
            return fake_analyzer

    class _FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def execute(self, _stmt):
            return _FakeExecResult()

    fake_msg = DeviceMessage(
        id=uuid.uuid4(),
        analyzer_id=fake_analyzer.id,
        direction="inbound",
        raw_payload="",
        protocol_detected="HL7_MLLP",
        parse_status="matched",
    )

    with (
        patch("app.lis_worker.runner.get_session_factory", return_value=lambda: _FakeSession()),
        patch(
            "app.lis_worker.runner.DeviceMessageProcessor.process_raw_payload",
            new=AsyncMock(return_value=(fake_msg, [])),
        ) as mock_proc,
    ):
        server = await asyncio.start_server(
            lambda r, w: worker.handle_tcp_client(fake_analyzer.id, r, w),
            host="127.0.0.1",
            port=0,
        )
        port = server.sockets[0].getsockname()[1]
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            mllp_msg = wrap_mllp(
                "MSH|^~\\&|BC-6800|LAB|SAITECH|HOSP|20261203120000||ORU^R01|TCP99|P|2.3.1\r"
                "OBR|1|LAB-000001||CBC\r"
                "OBX|1|NM|WBC||7.2|10^3/uL\r"
            )
            writer.write(mllp_msg)
            await writer.drain()
            ack = await asyncio.wait_for(reader.readuntil(b"\x1c\x0d"), timeout=3.0)
            assert b"MSA|AA|TCP99" in ack
            assert mock_proc.await_count == 1
            writer.close()
            await writer.wait_closed()
        finally:
            server.close()
            await server.wait_closed()
