from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.base_model import (
    JSON_VARIANT,
    MONEY_TYPE,
    QTY_TYPE,
    RATE_TYPE,
    AuditedMasterMixin,
    Base,
    LedgerRecordMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utc_now,
)


class Patient(AuditedMasterMixin, Base):
    """Master Patient Index / EMR Registration."""

    __tablename__ = "patients"
    __table_args__ = (
        CheckConstraint("gender IN ('M', 'F', 'O')", name="valid_patient_gender"),
        {"schema": "his"},
    )

    mrn: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    national_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    full_name_en: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    full_name_ar: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    gender: Mapped[str] = mapped_column(String(4), nullable=False)
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    blood_group: Mapped[str | None] = mapped_column(String(10), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    emergency_contact_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    allergies_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    chronic_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_vip: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MedicalService(AuditedMasterMixin, Base):
    """Billable hospital services, procedures, labs, imaging, OT packages, and room tariffs."""

    __tablename__ = "medical_services"
    __table_args__ = (
        CheckConstraint(
            "category IN ('consultation','procedure','lab','radiology','ot','room','package','other')",
            name="valid_service_category",
        ),
        {"schema": "his"},
    )

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    department_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="SET NULL"), nullable=True
    )
    base_price: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    is_package: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_doctor_commission_pct: Mapped[Decimal] = mapped_column(
        RATE_TYPE, nullable=False, default=Decimal("0")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ServicePackage(AuditedMasterMixin, Base):
    __tablename__ = "service_packages"
    __table_args__ = ({"schema": "his"},)

    package_service_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.medical_services.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    package_price: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    max_los_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    items: Mapped[list["ServicePackageItem"]] = relationship(
        back_populates="package", cascade="all, delete-orphan"
    )


class ServicePackageItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "service_package_items"
    __table_args__ = ({"schema": "his"},)

    package_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.service_packages.id", ondelete="CASCADE"), nullable=False
    )
    component_service_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.medical_services.id", ondelete="RESTRICT"),
        nullable=True,
    )
    pharmacy_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=True
    )
    quantity: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False, default=Decimal("1"))
    allocated_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )

    package: Mapped["ServicePackage"] = relationship(back_populates="items")


class PriceList(AuditedMasterMixin, Base):
    __tablename__ = "price_lists"
    __table_args__ = ({"schema": "his"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PriceListItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "price_list_items"
    __table_args__ = (
        UniqueConstraint("price_list_id", "service_id", name="uq_pricelist_service"),
        {"schema": "his"},
    )

    price_list_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.price_lists.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.medical_services.id", ondelete="CASCADE"), nullable=False
    )
    unit_price: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)


class DoctorSchedule(AuditedMasterMixin, Base):
    __tablename__ = "doctor_schedules"
    __table_args__ = (
        CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="valid_weekday"),
        {"schema": "his"},
    )

    doctor_staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="CASCADE"), nullable=False
    )
    clinic_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    slot_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    max_patients: Mapped[int] = mapped_column(Integer, nullable=False, default=30)


class Booking(LedgerRecordMixin, Base):
    """Outpatient appointment & check-in queue."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint(
            "status IN ('booked','checked_in','in_consultation','completed','cancelled','no_show')",
            name="valid_booking_status",
        ),
        {"schema": "his"},
    )

    booking_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    doctor_staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    clinic_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    appointment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    slot_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    queue_number: Mapped[int] = mapped_column(Integer, nullable=False)
    visit_type: Mapped[str] = mapped_column(String(20), nullable=False, default="new")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="booked")
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Ward(AuditedMasterMixin, Base):
    __tablename__ = "wards"
    __table_args__ = ({"schema": "his"},)

    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    ward_type: Mapped[str] = mapped_column(String(30), nullable=False, default="general")
    gender_restriction: Mapped[str | None] = mapped_column(String(10), nullable=True)


class Room(AuditedMasterMixin, Base):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("ward_id", "room_number", name="uq_ward_room_num"),
        {"schema": "his"},
    )

    ward_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.wards.id", ondelete="CASCADE"), nullable=False
    )
    room_number: Mapped[str] = mapped_column(String(30), nullable=False)
    room_class: Mapped[str] = mapped_column(String(30), nullable=False, default="general")
    daily_rate_service_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.medical_services.id", ondelete="SET NULL"),
        nullable=True,
    )


class Bed(AuditedMasterMixin, Base):
    __tablename__ = "beds"
    __table_args__ = (
        UniqueConstraint("room_id", "bed_code", name="uq_room_bed_code"),
        CheckConstraint(
            "status IN ('available', 'occupied', 'cleaning', 'maintenance', 'reserved')",
            name="valid_bed_status",
        ),
        {"schema": "his"},
    )

    room_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.rooms.id", ondelete="CASCADE"), nullable=False
    )
    bed_code: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="available")


class Admission(LedgerRecordMixin, Base):
    __tablename__ = "admissions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('admitted', 'discharged', 'transferred', 'deceased')",
            name="valid_admission_status",
        ),
        {"schema": "his"},
    )

    admission_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    admitting_doctor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    attending_doctor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    current_bed_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.beds.id", ondelete="RESTRICT"), nullable=False
    )
    admission_type: Mapped[str] = mapped_column(String(24), nullable=False, default="elective")
    admitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="admitted")


class BedTransfer(LedgerRecordMixin, Base):
    __tablename__ = "bed_transfers"
    __table_args__ = ({"schema": "his"},)

    admission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.admissions.id", ondelete="CASCADE"), nullable=False
    )
    from_bed_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.beds.id", ondelete="RESTRICT"), nullable=False
    )
    to_bed_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.beds.id", ondelete="RESTRICT"), nullable=False
    )
    transferred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class Encounter(LedgerRecordMixin, Base):
    """Unified outpatient, ER, or inpatient clinical encounter."""

    __tablename__ = "encounters"
    __table_args__ = (
        CheckConstraint(
            "encounter_type IN ('outpatient', 'emergency', 'inpatient', 'day_case')",
            name="valid_enc_type",
        ),
        {"schema": "his"},
    )

    encounter_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.bookings.id", ondelete="SET NULL"), nullable=True
    )
    admission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.admissions.id", ondelete="SET NULL"), nullable=True
    )
    doctor_staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    encounter_type: Mapped[str] = mapped_column(String(20), nullable=False, default="outpatient")
    chief_complaint: Mapped[str | None] = mapped_column(Text, nullable=True)
    hpi: Mapped[str | None] = mapped_column(Text, nullable=True)
    examination_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    clinical_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IcdCode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "icd_codes"
    __table_args__ = (
        UniqueConstraint("version", "code", name="uq_icd_ver_code"),
        {"schema": "his"},
    )

    version: Mapped[str] = mapped_column(String(12), nullable=False, default="ICD-10")
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    title_en: Mapped[str] = mapped_column(String(300), nullable=False)
    title_ar: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_billable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class EncounterDiagnosis(LedgerRecordMixin, Base):
    __tablename__ = "encounter_diagnoses"
    __table_args__ = (
        CheckConstraint(
            "diagnosis_type IN ('primary', 'secondary', 'admitting', 'discharge')",
            name="valid_diag_type",
        ),
        {"schema": "his"},
    )

    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="CASCADE"), nullable=False
    )
    icd_code_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.icd_codes.id", ondelete="RESTRICT"), nullable=False
    )
    diagnosis_type: Mapped[str] = mapped_column(String(20), nullable=False, default="primary")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DischargeSummary(LedgerRecordMixin, Base):
    __tablename__ = "discharge_summaries"
    __table_args__ = ({"schema": "his"},)

    admission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.admissions.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="SET NULL"), nullable=True
    )
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    hospital_course: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    condition_at_discharge: Mapped[str] = mapped_column(String(60), nullable=False)
    finalized_by_doctor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    finalized_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ClinicalOrder(LedgerRecordMixin, Base):
    __tablename__ = "clinical_orders"
    __table_args__ = (
        CheckConstraint(
            "order_type IN ('service', 'lab', 'radiology', 'procedure')", name="valid_co_type"
        ),
        CheckConstraint("priority IN ('routine', 'urgent', 'stat')", name="valid_co_prio"),
        {"schema": "his"},
    )

    order_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    ordered_by_doctor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.medical_services.id", ondelete="RESTRICT"), nullable=False
    )
    order_type: Mapped[str] = mapped_column(String(20), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="routine")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    clinical_indication: Mapped[str | None] = mapped_column(Text, nullable=True)


class Prescription(LedgerRecordMixin, Base):
    """Physician e-Prescription routed directly to Pharmacy."""

    __tablename__ = "prescriptions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'sent', 'partially_dispensed', 'dispensed', 'cancelled')",
            name="valid_rx_status",
        ),
        {"schema": "his"},
    )

    rx_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    doctor_staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="sent")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    items: Mapped[list["PrescriptionItem"]] = relationship(
        back_populates="prescription", cascade="all, delete-orphan"
    )


class PrescriptionItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "prescription_items"
    __table_args__ = ({"schema": "his"},)

    prescription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.prescriptions.id", ondelete="CASCADE"), nullable=False
    )
    drug_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    dose: Mapped[str] = mapped_column(String(80), nullable=False)
    frequency: Mapped[str] = mapped_column(String(80), nullable=False)
    route: Mapped[str] = mapped_column(String(40), nullable=False, default="oral")
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    quantity_prescribed: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    quantity_dispensed: Mapped[Decimal] = mapped_column(
        QTY_TYPE, nullable=False, default=Decimal("0")
    )
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)

    prescription: Mapped["Prescription"] = relationship(back_populates="items")


class VitalSign(LedgerRecordMixin, Base):
    __tablename__ = "vital_signs"
    __table_args__ = ({"schema": "his"},)

    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="SET NULL"), nullable=True
    )
    admission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.admissions.id", ondelete="SET NULL"), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    temp_c: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    bp_systolic: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bp_diastolic: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pulse_bpm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resp_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spo2_pct: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    height_cm: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    pain_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    blood_glucose: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)


class MarSchedule(LedgerRecordMixin, Base):
    __tablename__ = "mar_schedules"
    __table_args__ = ({"schema": "his"},)

    admission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.admissions.id", ondelete="CASCADE"), nullable=False
    )
    prescription_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.prescription_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    scheduled_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    dose_text: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="scheduled")


class MarAdministration(LedgerRecordMixin, Base):
    __tablename__ = "mar_administrations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('given', 'held', 'refused', 'missed')", name="valid_mar_status"
        ),
        {"schema": "his"},
    )

    mar_schedule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.mar_schedules.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.batches.id", ondelete="SET NULL"), nullable=True
    )
    administered_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False
    )
    administered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class OtTheatre(AuditedMasterMixin, Base):
    __tablename__ = "ot_theatres"
    __table_args__ = ({"schema": "his"},)

    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    theatre_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Surgery(LedgerRecordMixin, Base):
    __tablename__ = "surgeries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('booked','confirmed','in_ot','pacu','completed','cancelled')",
            name="valid_surgery_status",
        ),
        {"schema": "his"},
    )

    surgery_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    admission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.admissions.id", ondelete="SET NULL"), nullable=True
    )
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="SET NULL"), nullable=True
    )
    theatre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.ot_theatres.id", ondelete="RESTRICT"), nullable=False
    )
    lead_surgeon_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    anesthetist_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="SET NULL"), nullable=True
    )
    procedure_service_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.medical_services.id", ondelete="RESTRICT"), nullable=False
    )
    package_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.service_packages.id", ondelete="SET NULL"), nullable=True
    )
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actual_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="booked")
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class SurgeryTeamMember(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "surgery_team_members"
    __table_args__ = ({"schema": "his"},)

    surgery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.surgeries.id", ondelete="CASCADE"), nullable=False
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    commission_pct: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False, default=Decimal("0"))


class OtPreopChecklist(LedgerRecordMixin, Base):
    __tablename__ = "ot_preop_checklists"
    __table_args__ = ({"schema": "his"},)

    surgery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.surgeries.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    checklist_data: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False)
    verified_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False
    )
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class OtAnesthesiaRecord(LedgerRecordMixin, Base):
    __tablename__ = "ot_anesthesia_records"
    __table_args__ = ({"schema": "his"},)

    surgery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.surgeries.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    asa_class: Mapped[str] = mapped_column(String(10), nullable=False)
    anesthesia_type: Mapped[str] = mapped_column(String(40), nullable=False)
    airway_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    induction_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    extubation_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    intraop_vitals: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    fluids_in_ml: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blood_loss_ml: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class OtSurgeonNote(LedgerRecordMixin, Base):
    __tablename__ = "ot_surgeon_notes"
    __table_args__ = ({"schema": "his"},)

    surgery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.surgeries.id", ondelete="CASCADE"), nullable=False
    )
    author_staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    preop_diagnosis: Mapped[str] = mapped_column(Text, nullable=False)
    postop_diagnosis: Mapped[str] = mapped_column(Text, nullable=False)
    operative_findings: Mapped[str] = mapped_column(Text, nullable=False)
    procedure_details: Mapped[str] = mapped_column(Text, nullable=False)
    postop_orders: Mapped[str | None] = mapped_column(Text, nullable=True)


class OtConsumable(LedgerRecordMixin, Base):
    __tablename__ = "ot_consumables"
    __table_args__ = ({"schema": "his"},)

    surgery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.surgeries.id", ondelete="CASCADE"), nullable=False
    )
    pharmacy_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.batches.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    is_included_in_package: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    gdn_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.goods_delivery_notes.id", ondelete="SET NULL"),
        nullable=True,
    )


class PacuRecord(LedgerRecordMixin, Base):
    __tablename__ = "pacu_records"
    __table_args__ = ({"schema": "his"},)

    surgery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.surgeries.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    arrival_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    discharge_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    aldrete_score_arrival: Mapped[int] = mapped_column(Integer, nullable=False)
    aldrete_score_discharge: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vitals_series: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    complications: Mapped[str | None] = mapped_column(Text, nullable=True)
    discharged_to_ward_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.wards.id", ondelete="SET NULL"), nullable=True
    )


# ------------------------------------------------------------------------------
# Toggleable Specialized Clinical Modules
# ------------------------------------------------------------------------------


class DialysisSession(LedgerRecordMixin, Base):
    __tablename__ = "dialysis_sessions"
    __table_args__ = ({"schema": "his"},)

    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    machine_code: Mapped[str] = mapped_column(String(40), nullable=False)
    access_type: Mapped[str] = mapped_column(String(40), nullable=False)
    pre_weight_kg: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False)
    post_weight_kg: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    target_uf_ml: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_uf_ml: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fluid_balance_ml: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bp_series: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    heparin_dose: Mapped[str | None] = mapped_column(String(60), nullable=True)
    complications: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OphthalmologyExam(LedgerRecordMixin, Base):
    __tablename__ = "ophthalmology_exams"
    __table_args__ = ({"schema": "his"},)

    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    va_od: Mapped[str | None] = mapped_column(String(30), nullable=True)
    va_os: Mapped[str | None] = mapped_column(String(30), nullable=True)
    refraction_od: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    refraction_os: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    iop_od: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    iop_os: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    slit_lamp_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    fundus_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    eye_surgery_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class EndoscopyReport(LedgerRecordMixin, Base):
    __tablename__ = "endoscopy_reports"
    __table_args__ = ({"schema": "his"},)

    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    procedure_type: Mapped[str] = mapped_column(String(50), nullable=False)
    scope_serial: Mapped[str | None] = mapped_column(String(60), nullable=True)
    sedation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    findings: Mapped[str] = mapped_column(Text, nullable=False)
    biopsy_taken: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recommendation: Mapped[str | None] = mapped_column(Text, nullable=True)


class ObgynDelivery(LedgerRecordMixin, Base):
    __tablename__ = "obgyn_deliveries"
    __table_args__ = ({"schema": "his"},)

    admission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.admissions.id", ondelete="RESTRICT"), nullable=False
    )
    mother_patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    attending_doctor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    delivery_type: Mapped[str] = mapped_column(String(40), nullable=False)
    delivery_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    gestational_weeks: Mapped[int] = mapped_column(Integer, nullable=False)
    placenta_status: Mapped[str | None] = mapped_column(String(120), nullable=True)
    estimated_blood_loss_ml: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    complications: Mapped[str | None] = mapped_column(Text, nullable=True)


class NeonatologyNewborn(LedgerRecordMixin, Base):
    __tablename__ = "neonatology_newborns"
    __table_args__ = ({"schema": "his"},)

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.obgyn_deliveries.id", ondelete="CASCADE"), nullable=False
    )
    newborn_patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    birth_weight_g: Mapped[int] = mapped_column(Integer, nullable=False)
    length_cm: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False)
    head_circumference_cm: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False)
    apgar_1min: Mapped[int] = mapped_column(Integer, nullable=False)
    apgar_5min: Mapped[int] = mapped_column(Integer, nullable=False)
    apgar_10min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dysmorphic_assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    resuscitation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    vitamin_k_given: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    bcg_given: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class CardiologyEchoReport(LedgerRecordMixin, Base):
    __tablename__ = "cardiology_echo_reports"
    __table_args__ = ({"schema": "his"},)

    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    lvef_pct: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    lvidd_mm: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    lvids_mm: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    valves_assessment: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    wall_motion: Mapped[str | None] = mapped_column(Text, nullable=True)
    pericardium: Mapped[str | None] = mapped_column(Text, nullable=True)
    conclusion: Mapped[str] = mapped_column(Text, nullable=False)


class PhysiotherapySession(LedgerRecordMixin, Base):
    __tablename__ = "physiotherapy_sessions"
    __table_args__ = ({"schema": "his"},)

    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    therapist_staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    modality: Mapped[str] = mapped_column(String(100), nullable=False)
    rom_measurements: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    pain_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pain_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    functional_goals: Mapped[str | None] = mapped_column(Text, nullable=True)
    session_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class NutritionAssessment(LedgerRecordMixin, Base):
    __tablename__ = "nutrition_assessments"
    __table_args__ = ({"schema": "his"},)

    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    dietitian_staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    bmi: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    caloric_target_kcal: Mapped[int | None] = mapped_column(Integer, nullable=True)
    protein_target_g: Mapped[Decimal | None] = mapped_column(RATE_TYPE, nullable=True)
    malnutrition_score: Mapped[str | None] = mapped_column(String(40), nullable=True)
    diet_prescription: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


# ------------------------------------------------------------------------------
# Health Insurance, TPA Contracts & Medical Billing
# ------------------------------------------------------------------------------


class InsuranceCompany(AuditedMasterMixin, Base):
    __tablename__ = "insurance_companies"
    __table_args__ = ({"schema": "his"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(180), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    is_tpa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tax_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receivable_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    credit_days: Mapped[int] = mapped_column(Integer, nullable=False, default=45)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class InsurancePlan(AuditedMasterMixin, Base):
    __tablename__ = "insurance_plans"
    __table_args__ = (
        UniqueConstraint("company_id", "plan_code", name="uq_ins_company_plan"),
        {"schema": "his"},
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.insurance_companies.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    annual_limit: Mapped[Decimal | None] = mapped_column(MONEY_TYPE, nullable=True)
    default_copay_pct: Mapped[Decimal] = mapped_column(
        RATE_TYPE, nullable=False, default=Decimal("20")
    )
    requires_preauth_over_amount: Mapped[Decimal | None] = mapped_column(MONEY_TYPE, nullable=True)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date] = mapped_column(Date, nullable=False)


class InsurancePlanDeptRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "insurance_plan_dept_rules"
    __table_args__ = ({"schema": "his"},)

    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.insurance_plans.id", ondelete="CASCADE"), nullable=False
    )
    department_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="SET NULL"), nullable=True
    )
    service_category: Mapped[str | None] = mapped_column(String(30), nullable=True)
    coverage_pct: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False)
    copay_pct: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False)
    max_limit_per_visit: Mapped[Decimal | None] = mapped_column(MONEY_TYPE, nullable=True)
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class InsurancePlanDrugRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "insurance_plan_drug_rules"
    __table_args__ = ({"schema": "his"},)

    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.insurance_plans.id", ondelete="CASCADE"), nullable=False
    )
    pharmacy_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="CASCADE"), nullable=True
    )
    drug_category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacy.item_categories.id", ondelete="CASCADE"),
        nullable=True,
    )
    is_covered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    coverage_pct: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False, default=Decimal("80"))
    copay_pct: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False, default=Decimal("20"))
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class PatientInsurancePolicy(AuditedMasterMixin, Base):
    __tablename__ = "patient_insurance_policies"
    __table_args__ = ({"schema": "his"},)

    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="CASCADE"), nullable=False
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.insurance_plans.id", ondelete="RESTRICT"), nullable=False
    )
    policy_number: Mapped[str] = mapped_column(String(80), nullable=False)
    card_number: Mapped[str] = mapped_column(String(80), nullable=False)
    member_relation: Mapped[str] = mapped_column(String(30), nullable=False, default="self")
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class InsurancePreapproval(LedgerRecordMixin, Base):
    __tablename__ = "insurance_preapprovals"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired')", name="valid_preauth_status"
        ),
        {"schema": "his"},
    )

    approval_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    patient_policy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.patient_insurance_policies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="RESTRICT"), nullable=False
    )
    requested_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    approved_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    reference_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.attachments.id", ondelete="SET NULL"), nullable=True
    )


class InsuranceClaim(LedgerRecordMixin, Base):
    __tablename__ = "insurance_claims"
    __table_args__ = ({"schema": "his"},)

    claim_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.insurance_companies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    period_from: Mapped[date] = mapped_column(Date, nullable=False)
    period_to: Mapped[date] = mapped_column(Date, nullable=False)
    total_claimed: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    total_approved: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    total_rejected: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    exported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )


class Invoice(LedgerRecordMixin, Base):
    """Patient & Insurance Split-Billing Invoice."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'posted', 'partially_paid', 'paid', 'cancelled', 'refunded')",
            name="valid_inv_status",
        ),
        {"schema": "his"},
    )

    invoice_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.patients.id", ondelete="RESTRICT"), nullable=False
    )
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.encounters.id", ondelete="SET NULL"), nullable=True
    )
    admission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.admissions.id", ondelete="SET NULL"), nullable=True
    )
    patient_policy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.patient_insurance_policies.id", ondelete="SET NULL"),
        nullable=True,
    )
    price_list_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.price_lists.id", ondelete="SET NULL"), nullable=True
    )
    gross_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    discount_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    tax_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    net_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    patient_share: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    insurance_share: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    paid_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    balance_due: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="posted")
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )

    lines: Mapped[list["InvoiceLine"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan"
    )


class InvoiceLine(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "invoice_lines"
    __table_args__ = ({"schema": "his"},)

    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.invoices.id", ondelete="CASCADE"), nullable=False
    )
    clinical_order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.clinical_orders.id", ondelete="SET NULL"), nullable=True
    )
    service_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.medical_services.id", ondelete="RESTRICT"),
        nullable=True,
    )
    pharmacy_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pharmacy.items.id", ondelete="RESTRICT"), nullable=True
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    qty: Mapped[Decimal] = mapped_column(QTY_TYPE, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    discount_pct: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False, default=Decimal("0"))
    discount_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    tax_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    patient_share: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    insurance_share: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    line_total: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    performing_doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="SET NULL"), nullable=True
    )
    department_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="SET NULL"), nullable=True
    )

    invoice: Mapped["Invoice"] = relationship(back_populates="lines")


class InsuranceClaimItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "insurance_claim_items"
    __table_args__ = (
        UniqueConstraint("claim_id", "invoice_id", name="uq_claim_invoice"),
        {"schema": "his"},
    )

    claim_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.insurance_claims.id", ondelete="CASCADE"), nullable=False
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.invoices.id", ondelete="RESTRICT"), nullable=False
    )
    claimed_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    approved_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class InvoicePayment(LedgerRecordMixin, Base):
    __tablename__ = "invoice_payments"
    __table_args__ = ({"schema": "his"},)

    receipt_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.invoices.id", ondelete="RESTRICT"), nullable=False
    )
    cashbox_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("accountant.cashboxes.id", ondelete="RESTRICT"), nullable=True
    )
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.bank_accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    payment_method: Mapped[str] = mapped_column(String(24), nullable=False, default="cash")
    amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    cashier_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False
    )
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )


class DoctorCommissionRule(AuditedMasterMixin, Base):
    __tablename__ = "doctor_commission_rules"
    __table_args__ = ({"schema": "his"},)

    doctor_staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("his.medical_services.id", ondelete="CASCADE"),
        nullable=True,
    )
    service_category: Mapped[str | None] = mapped_column(String(24), nullable=True)
    commission_type: Mapped[str] = mapped_column(String(16), nullable=False, default="percentage")
    rate_value: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False)
    calc_base: Mapped[str] = mapped_column(String(24), nullable=False, default="net_after_discount")


class DoctorCommissionLedger(LedgerRecordMixin, Base):
    __tablename__ = "doctor_commission_ledger"
    __table_args__ = (
        CheckConstraint(
            "status IN ('accrued', 'approved', 'exported_to_payroll', 'paid')",
            name="valid_comm_status",
        ),
        {"schema": "his"},
    )

    doctor_staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.invoices.id", ondelete="RESTRICT"), nullable=False
    )
    invoice_line_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("his.invoice_lines.id", ondelete="RESTRICT"), nullable=False
    )
    base_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    commission_rate: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False)
    commission_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="accrued")
    payroll_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.payroll_runs.id", ondelete="SET NULL"), nullable=True
    )
