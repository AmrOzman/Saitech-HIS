from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.core.schemas import ORMModel


class TestCategoryCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name_en: str = Field(min_length=2, max_length=120)
    name_ar: str = Field(min_length=2, max_length=120)


class TestCategoryOut(ORMModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str


class SpecimenTypeCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name_en: str = Field(min_length=2, max_length=120)
    name_ar: str = Field(min_length=2, max_length=120)
    container_color: str | None = None
    handling_notes: str | None = None


class SpecimenTypeOut(ORMModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str
    container_color: str | None


class ReferenceRangeInput(BaseModel):
    gender: Literal["M", "F", "ALL"] = "ALL"
    age_min_days: int = Field(default=0, ge=0)
    age_max_days: int = Field(default=45000, ge=0)
    low_normal: Decimal | None = None
    high_normal: Decimal | None = None
    critical_low: Decimal | None = None
    critical_high: Decimal | None = None
    text_normal: str | None = None
    interpretation_notes: str | None = None


class ReferenceRangeOut(ORMModel):
    id: uuid.UUID
    lab_test_id: uuid.UUID
    gender: str
    age_min_days: int
    age_max_days: int
    low_normal: Decimal | None
    high_normal: Decimal | None
    critical_low: Decimal | None
    critical_high: Decimal | None
    text_normal: str | None


class LabTestCreate(BaseModel):
    test_code: str = Field(min_length=1, max_length=50)
    his_service_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    specimen_type_id: uuid.UUID | None = None
    name_en: str = Field(min_length=1, max_length=180)
    name_ar: str = Field(min_length=1, max_length=180)
    is_panel: bool = False
    result_type: Literal["numeric", "text", "coded", "culture"] = "numeric"
    unit: str | None = None
    decimal_places: int = Field(default=2, ge=0, le=6)
    turnaround_minutes: int = Field(default=60, ge=1)
    loinc_code: str | None = None
    component_test_ids: list[uuid.UUID] = Field(default_factory=list)
    reference_ranges: list[ReferenceRangeInput] = Field(default_factory=list)


class LabTestOut(ORMModel):
    id: uuid.UUID
    test_code: str
    his_service_id: uuid.UUID | None
    category_id: uuid.UUID | None
    specimen_type_id: uuid.UUID | None
    name_en: str
    name_ar: str
    is_panel: bool
    result_type: str
    unit: str | None
    decimal_places: int
    loinc_code: str | None
    is_active: bool


class LabOrderCreate(BaseModel):
    branch_id: uuid.UUID
    patient_id: uuid.UUID
    encounter_id: uuid.UUID | None = None
    clinical_order_id: uuid.UUID | None = None
    priority: Literal["routine", "urgent", "stat"] = "routine"
    test_ids: list[uuid.UUID] = Field(min_length=1)


class LabSampleOut(ORMModel):
    id: uuid.UUID
    sample_barcode: str
    lab_order_id: uuid.UUID
    specimen_type_id: uuid.UUID
    status: str
    rejection_reason: str | None
    collected_at: datetime | None


class LabOrderOut(ORMModel):
    id: uuid.UUID
    lab_no: str
    branch_id: uuid.UUID
    patient_id: uuid.UUID
    encounter_id: uuid.UUID | None
    priority: str
    status: str
    collected_at: datetime | None
    received_at: datetime | None
    verified_at: datetime | None


class LabResultEntryInput(BaseModel):
    lab_test_id: uuid.UUID
    raw_value: str = Field(min_length=1, max_length=255)
    comments: str | None = None


class LabResultOut(ORMModel):
    id: uuid.UUID
    lab_order_id: uuid.UUID
    lab_test_id: uuid.UUID
    sample_id: uuid.UUID | None
    raw_value: str
    numeric_value: Decimal | None
    unit: str | None
    flag: str
    source: str
    device_id: uuid.UUID | None
    is_verified: bool
    verified_at: datetime | None
    comments: str | None


class SampleCollectInput(BaseModel):
    sample_id: uuid.UUID
    action: Literal["collect", "receive", "reject"]
    rejection_reason: str | None = None


AnalyzerProtocolLiteral = Literal[
    "HL7_MLLP",
    "ASTM_E1394",
    "SYSMEX_XP",
    "MINDRAY_BC3000",
    "MINDRAY_BS200",
    "ZYBIO_Z3",
    "EMD22",
]


class AnalyzerCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=150)
    manufacturer: str = Field(min_length=2, max_length=100)
    model: str = Field(min_length=2, max_length=100)
    location_id: uuid.UUID | None = None
    service_user_id: uuid.UUID | None = None
    protocol: AnalyzerProtocolLiteral
    transport: Literal["tcp_server", "tcp_client", "serial"] = "tcp_server"
    listen_port: int | None = Field(default=None, ge=1024, le=65535)
    remote_host: str | None = None
    serial_port: str | None = None
    baud_rate: int | None = 9600
    encoding: str = "utf-8"
    is_active: bool = True


class AnalyzerOut(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    manufacturer: str
    model: str
    location_id: uuid.UUID | None
    service_user_id: uuid.UUID
    protocol: str
    transport: str
    listen_port: int | None
    serial_port: str | None
    baud_rate: int | None
    is_active: bool
    connection_status: str
    last_heartbeat_at: datetime | None


class AnalyzerMappingInput(BaseModel):
    device_test_code: str = Field(min_length=1, max_length=60)
    lab_test_id: uuid.UUID
    multiplier: Decimal = Field(default=Decimal("1"), gt=0)
    unit_override: str | None = None
    is_active: bool = True


class AnalyzerMappingOut(ORMModel):
    id: uuid.UUID
    analyzer_id: uuid.UUID
    device_test_code: str
    lab_test_id: uuid.UUID
    multiplier: Decimal
    unit_override: str | None
    is_active: bool


class DeviceMessageOut(ORMModel):
    id: uuid.UUID
    analyzer_id: uuid.UUID
    direction: str
    raw_payload: str
    parsed_sample_id: str | None
    protocol_detected: str
    parse_status: str
    error_detail: str | None
    retry_count: int
    received_at: datetime
    processed_at: datetime | None
