from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.base_model import (
    RATE_TYPE,
    AuditedMasterMixin,
    Base,
    LedgerRecordMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utc_now,
)


class TestCategory(AuditedMasterMixin, Base):
    __tablename__ = "test_categories"
    __table_args__ = ({"schema": "lis"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(120), nullable=False)


class SpecimenType(AuditedMasterMixin, Base):
    __tablename__ = "specimen_types"
    __table_args__ = ({"schema": "lis"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(120), nullable=False)
    container_color: Mapped[str | None] = mapped_column(String(40), nullable=True)
    handling_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class LabTest(AuditedMasterMixin, Base):
    __tablename__ = "lab_tests"
    __table_args__ = (
        CheckConstraint(
            "result_type IN ('numeric', 'text', 'coded', 'culture')", name="valid_lab_res_type"
        ),
        {"schema": "lis"},
    )

    test_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    his_service_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.medical_services.id", ondelete="SET NULL"),
        nullable=True,
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lis.test_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    specimen_type_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lis.specimen_types.id", ondelete="SET NULL"),
        nullable=True,
    )
    name_en: Mapped[str] = mapped_column(String(180), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    is_panel: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    result_type: Mapped[str] = mapped_column(String(20), nullable=False, default="numeric")
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decimal_places: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    turnaround_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    loinc_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class LabPanelItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "lab_panel_items"
    __table_args__ = (
        UniqueConstraint("panel_test_id", "component_test_id", name="uq_panel_component"),
        {"schema": "lis"},
    )

    panel_test_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.lab_tests.id", ondelete="CASCADE"), nullable=False
    )
    component_test_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.lab_tests.id", ondelete="CASCADE"), nullable=False
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class ReferenceRange(AuditedMasterMixin, Base):
    """Age (in days) and gender-specific normal and critical value ranges."""

    __tablename__ = "reference_ranges"
    __table_args__ = (
        CheckConstraint("gender IN ('M', 'F', 'ALL')", name="valid_range_gender"),
        {"schema": "lis"},
    )

    lab_test_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.lab_tests.id", ondelete="CASCADE"), nullable=False
    )
    gender: Mapped[str] = mapped_column(String(4), nullable=False, default="ALL")
    age_min_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    age_max_days: Mapped[int] = mapped_column(Integer, nullable=False, default=45000)
    low_normal: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    high_normal: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    critical_low: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    critical_high: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    text_normal: Mapped[str | None] = mapped_column(String(150), nullable=True)
    interpretation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class LabOrder(LedgerRecordMixin, Base):
    __tablename__ = "lab_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ordered','collected','received_in_lab','in_progress','verified','released','cancelled')",
            name="valid_lab_order_status",
        ),
        {"schema": "lis"},
    )

    lab_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    clinical_order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.clinical_orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="SET NULL"), nullable=True
    )
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="routine")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ordered")
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="SET NULL"), nullable=True
    )
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="SET NULL"), nullable=True
    )


class LabSample(LedgerRecordMixin, Base):
    __tablename__ = "lab_samples"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'collected', 'rejected', 'processed')",
            name="valid_sample_status",
        ),
        {"schema": "lis"},
    )

    sample_barcode: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    lab_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.lab_orders.id", ondelete="CASCADE"), nullable=False
    )
    specimen_type_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lis.specimen_types.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Analyzer(AuditedMasterMixin, Base):
    """Configured automated laboratory analyzer and connection settings."""

    __tablename__ = "analyzers"
    __table_args__ = (
        CheckConstraint(
            "protocol IN ('HL7_MLLP','ASTM_E1394','SYSMEX_XP','MINDRAY_BC3000','MINDRAY_BS200','ZYBIO_Z3','EMD22')",
            name="valid_analyzer_protocol",
        ),
        CheckConstraint(
            "transport IN ('tcp_server', 'tcp_client', 'serial')", name="valid_analyzer_transport"
        ),
        {"schema": "lis"},
    )

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="SET NULL"), nullable=True
    )
    service_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False
    )
    protocol: Mapped[str] = mapped_column(String(30), nullable=False)
    transport: Mapped[str] = mapped_column(String(20), nullable=False, default="tcp_server")
    listen_port: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    remote_host: Mapped[str | None] = mapped_column(String(120), nullable=True)
    serial_port: Mapped[str | None] = mapped_column(String(60), nullable=True)
    baud_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    encoding: Mapped[str] = mapped_column(String(30), nullable=False, default="utf-8")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    connection_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="disconnected"
    )
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    test_mappings: Mapped[list["AnalyzerTestMapping"]] = relationship(
        back_populates="analyzer", cascade="all, delete-orphan"
    )


class AnalyzerTestMapping(AuditedMasterMixin, Base):
    """UI-driven mapping from Analyzer Device Test Code (e.g. WBC) to HIS/LIS Test."""

    __tablename__ = "analyzer_test_mappings"
    __table_args__ = (
        UniqueConstraint("analyzer_id", "device_test_code", name="uq_analyzer_device_code"),
        {"schema": "lis"},
    )

    analyzer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.analyzers.id", ondelete="CASCADE"), nullable=False
    )
    device_test_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    lab_test_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.lab_tests.id", ondelete="RESTRICT"), nullable=False
    )
    multiplier: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False, default=Decimal("1"))
    unit_override: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    analyzer: Mapped["Analyzer"] = relationship(back_populates="test_mappings")


class DeviceMessage(LedgerRecordMixin, Base):
    """Raw incoming/outgoing analyzer frame log and retry queue."""

    __tablename__ = "device_messages"
    __table_args__ = (
        CheckConstraint(
            "parse_status IN ('received','parsed','matched','unmatched_sample','unmapped_codes','error','retried')",
            name="valid_msg_parse_status",
        ),
        {"schema": "lis"},
    )

    analyzer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.analyzers.id", ondelete="CASCADE"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False, default="inbound")
    raw_payload: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_sample_id: Mapped[str | None] = mapped_column(String(60), nullable=True, index=True)
    protocol_detected: Mapped[str] = mapped_column(String(30), nullable=False)
    parse_status: Mapped[str] = mapped_column(String(24), nullable=False, default="received")
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LabResult(LedgerRecordMixin, Base):
    __tablename__ = "lab_results"
    __table_args__ = (
        UniqueConstraint("lab_order_id", "lab_test_id", name="uq_order_test_result"),
        CheckConstraint("flag IN ('N', 'L', 'H', 'LL', 'HH', 'A')", name="valid_result_flag"),
        CheckConstraint("source IN ('manual', 'analyzer')", name="valid_result_source"),
        {"schema": "lis"},
    )

    lab_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.lab_orders.id", ondelete="CASCADE"), nullable=False
    )
    lab_test_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.lab_tests.id", ondelete="RESTRICT"), nullable=False
    )
    sample_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.lab_samples.id", ondelete="SET NULL"), nullable=True
    )
    raw_value: Mapped[str] = mapped_column(String(255), nullable=False)
    numeric_value: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    flag: Mapped[str] = mapped_column(String(4), nullable=False, default="N")
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="manual")
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("lis.analyzers.id", ondelete="SET NULL"), nullable=True
    )
    device_message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lis.device_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
