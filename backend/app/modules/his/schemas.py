from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.core.schemas import ORMModel


# ------------------------------------------------------------------------------
# Patients, Services & Reception Bookings
# ------------------------------------------------------------------------------


class PatientCreate(BaseModel):
    branch_id: uuid.UUID
    national_id: str | None = None
    full_name_en: str = Field(min_length=2, max_length=200)
    full_name_ar: str = Field(min_length=2, max_length=200)
    gender: Literal["M", "F", "O"]
    date_of_birth: date
    blood_group: str | None = None
    phone: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    address: str | None = None
    allergies_summary: str | None = None
    chronic_conditions: str | None = None
    is_vip: bool = False


class PatientOut(ORMModel):
    id: uuid.UUID
    mrn: str
    branch_id: uuid.UUID
    national_id: str | None
    full_name_en: str
    full_name_ar: str
    gender: str
    date_of_birth: date
    blood_group: str | None
    phone: str | None
    allergies_summary: str | None
    is_vip: bool


class MedicalServiceCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name_en: str = Field(min_length=2, max_length=200)
    name_ar: str = Field(min_length=2, max_length=200)
    category: Literal[
        "consultation", "procedure", "lab", "radiology", "ot", "room", "package", "other"
    ]
    department_location_id: uuid.UUID | None = None
    base_price: Decimal = Field(ge=0)
    is_package: bool = False
    default_doctor_commission_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)


class MedicalServiceOut(ORMModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str
    category: str
    department_location_id: uuid.UUID | None
    base_price: Decimal
    is_package: bool
    default_doctor_commission_pct: Decimal
    is_active: bool


class BookingCreate(BaseModel):
    branch_id: uuid.UUID
    patient_id: uuid.UUID
    doctor_staff_id: uuid.UUID
    clinic_location_id: uuid.UUID
    appointment_date: date
    slot_time: time | None = None
    visit_type: Literal["new", "follow_up", "emergency"] = "new"
    notes: str | None = None


class BookingOut(ORMModel):
    id: uuid.UUID
    booking_no: str
    patient_id: uuid.UUID
    doctor_staff_id: uuid.UUID
    clinic_location_id: uuid.UUID
    appointment_date: date
    slot_time: time | None
    queue_number: int
    visit_type: str
    status: str
    checked_in_at: datetime | None


# ------------------------------------------------------------------------------
# Physician Desktop: Encounters, ICD, Orders & e-Prescriptions
# ------------------------------------------------------------------------------


class EncounterCreate(BaseModel):
    branch_id: uuid.UUID
    patient_id: uuid.UUID
    booking_id: uuid.UUID | None = None
    admission_id: uuid.UUID | None = None
    doctor_staff_id: uuid.UUID
    location_id: uuid.UUID
    encounter_type: Literal["outpatient", "emergency", "inpatient", "day_case"] = "outpatient"
    chief_complaint: str | None = None
    hpi: str | None = None
    examination_notes: str | None = None
    clinical_notes: str | None = None


class EncounterOut(ORMModel):
    id: uuid.UUID
    encounter_no: str
    patient_id: uuid.UUID
    booking_id: uuid.UUID | None
    admission_id: uuid.UUID | None
    doctor_staff_id: uuid.UUID
    location_id: uuid.UUID
    encounter_type: str
    chief_complaint: str | None
    clinical_notes: str | None
    status: str
    started_at: datetime


class IcdCodeCreate(BaseModel):
    version: Literal["ICD-10", "ICD-11"] = "ICD-10"
    code: str = Field(min_length=2, max_length=20)
    title_en: str = Field(min_length=2, max_length=300)
    title_ar: str | None = None


class IcdCodeOut(ORMModel):
    id: uuid.UUID
    version: str
    code: str
    title_en: str
    title_ar: str | None


class EncounterDiagnosisCreate(BaseModel):
    icd_code_id: uuid.UUID
    diagnosis_type: Literal["primary", "secondary", "admitting", "discharge"] = "primary"
    notes: str | None = None


class ClinicalOrderCreate(BaseModel):
    branch_id: uuid.UUID
    service_id: uuid.UUID
    order_type: Literal["service", "lab", "radiology", "procedure"]
    priority: Literal["routine", "urgent", "stat"] = "routine"
    clinical_indication: str | None = None
    lab_test_ids: list[uuid.UUID] = Field(default_factory=list)


class ClinicalOrderOut(ORMModel):
    id: uuid.UUID
    order_no: str
    encounter_id: uuid.UUID
    patient_id: uuid.UUID
    service_id: uuid.UUID
    order_type: str
    priority: str
    status: str


class PrescriptionItemInput(BaseModel):
    drug_item_id: uuid.UUID
    dose: str = Field(min_length=1, max_length=80)
    frequency: str = Field(min_length=1, max_length=80)
    route: str = "oral"
    duration_days: int = Field(default=5, ge=1)
    quantity_prescribed: Decimal = Field(gt=0)
    instructions: str | None = None


class PrescriptionCreate(BaseModel):
    branch_id: uuid.UUID
    pharmacy_location_id: uuid.UUID | None = None
    notes: str | None = None
    items: list[PrescriptionItemInput] = Field(min_length=1)


class PrescriptionOut(ORMModel):
    id: uuid.UUID
    rx_no: str
    encounter_id: uuid.UUID
    patient_id: uuid.UUID
    doctor_staff_id: uuid.UUID
    pharmacy_location_id: uuid.UUID | None
    status: str


# ------------------------------------------------------------------------------
# Inpatient, Nursing Vitals & MAR
# ------------------------------------------------------------------------------


class WardCreate(BaseModel):
    location_id: uuid.UUID
    code: str = Field(min_length=2, max_length=40)
    name_en: str = Field(min_length=2, max_length=150)
    name_ar: str = Field(min_length=2, max_length=150)
    ward_type: str = "general"
    gender_restriction: Literal["M", "F"] | None = None


class RoomCreate(BaseModel):
    ward_id: uuid.UUID
    room_number: str
    room_class: str = "general"
    daily_rate_service_id: uuid.UUID | None = None


class BedCreate(BaseModel):
    room_id: uuid.UUID
    bed_code: str


class BedOut(ORMModel):
    id: uuid.UUID
    room_id: uuid.UUID
    bed_code: str
    status: str


class AdmissionCreate(BaseModel):
    branch_id: uuid.UUID
    patient_id: uuid.UUID
    admitting_doctor_id: uuid.UUID
    attending_doctor_id: uuid.UUID
    bed_id: uuid.UUID
    admission_type: str = "elective"


class AdmissionOut(ORMModel):
    id: uuid.UUID
    admission_no: str
    patient_id: uuid.UUID
    current_bed_id: uuid.UUID
    status: str
    admitted_at: datetime
    discharged_at: datetime | None


class BedTransferCreate(BaseModel):
    to_bed_id: uuid.UUID
    reason: str | None = None


class DischargeSummaryCreate(BaseModel):
    encounter_id: uuid.UUID | None = None
    summary_text: str
    hospital_course: str | None = None
    follow_up_instructions: str | None = None
    condition_at_discharge: str
    finalized_by_doctor_id: uuid.UUID


class VitalSignCreate(BaseModel):
    patient_id: uuid.UUID
    encounter_id: uuid.UUID | None = None
    admission_id: uuid.UUID | None = None
    temp_c: Decimal | None = None
    bp_systolic: int | None = None
    bp_diastolic: int | None = None
    pulse_bpm: int | None = None
    resp_rate: int | None = None
    spo2_pct: int | None = None
    weight_kg: Decimal | None = None
    height_cm: Decimal | None = None
    pain_score: int | None = None
    blood_glucose: Decimal | None = None


class MarScheduleCreate(BaseModel):
    admission_id: uuid.UUID
    prescription_item_id: uuid.UUID
    scheduled_time: datetime
    dose_text: str


class MarAdministerInput(BaseModel):
    status: Literal["given", "held", "refused", "missed"]
    batch_id: uuid.UUID | None = None
    notes: str | None = None


# ------------------------------------------------------------------------------
# Operating Theatre (OT), Anesthesia & PACU
# ------------------------------------------------------------------------------


class OtTheatreCreate(BaseModel):
    location_id: uuid.UUID
    theatre_code: str
    name_en: str
    name_ar: str


class SurgeryCreate(BaseModel):
    branch_id: uuid.UUID
    patient_id: uuid.UUID
    admission_id: uuid.UUID | None = None
    encounter_id: uuid.UUID | None = None
    theatre_id: uuid.UUID
    lead_surgeon_id: uuid.UUID
    anesthetist_id: uuid.UUID | None = None
    procedure_service_id: uuid.UUID
    package_id: uuid.UUID | None = None
    scheduled_start: datetime
    scheduled_end: datetime


class SurgeryOut(ORMModel):
    id: uuid.UUID
    surgery_no: str
    patient_id: uuid.UUID
    theatre_id: uuid.UUID
    status: str
    scheduled_start: datetime
    scheduled_end: datetime


class OtPreopChecklistInput(BaseModel):
    checklist_data: dict[str, Any]


class OtAnesthesiaInput(BaseModel):
    asa_class: str
    anesthesia_type: str
    airway_notes: str | None = None
    fluids_in_ml: int = 0
    blood_loss_ml: int = 0
    intraop_vitals: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None


class OtSurgeonNoteInput(BaseModel):
    author_staff_id: uuid.UUID
    preop_diagnosis: str
    postop_diagnosis: str
    operative_findings: str
    procedure_details: str
    postop_orders: str | None = None


class OtConsumableInput(BaseModel):
    branch_id: uuid.UUID
    warehouse_location_id: uuid.UUID
    pharmacy_item_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    is_included_in_package: bool = False


class PacuRecordInput(BaseModel):
    arrival_time: datetime
    discharge_time: datetime | None = None
    aldrete_score_arrival: int = Field(ge=0, le=10)
    aldrete_score_discharge: int | None = Field(default=None, ge=0, le=10)
    vitals_series: dict[str, Any] = Field(default_factory=dict)
    complications: str | None = None
    discharged_to_ward_id: uuid.UUID | None = None


# ------------------------------------------------------------------------------
# Toggleable Specialized Clinical Modules
# ------------------------------------------------------------------------------


class DialysisSessionCreate(BaseModel):
    encounter_id: uuid.UUID
    patient_id: uuid.UUID
    machine_code: str
    access_type: str
    pre_weight_kg: Decimal
    post_weight_kg: Decimal | None = None
    target_uf_ml: int
    actual_uf_ml: int | None = None
    fluid_balance_ml: int | None = None
    heparin_dose: str | None = None
    complications: str | None = None
    started_at: datetime
    ended_at: datetime | None = None


class OphthalmologyExamCreate(BaseModel):
    encounter_id: uuid.UUID
    patient_id: uuid.UUID
    va_od: str | None = None
    va_os: str | None = None
    refraction_od: dict[str, Any] = Field(default_factory=dict)
    refraction_os: dict[str, Any] = Field(default_factory=dict)
    iop_od: Decimal | None = None
    iop_os: Decimal | None = None
    slit_lamp_notes: str | None = None
    fundus_notes: str | None = None
    eye_surgery_notes: str | None = None


class EndoscopyReportCreate(BaseModel):
    encounter_id: uuid.UUID
    patient_id: uuid.UUID
    procedure_type: str
    scope_serial: str | None = None
    sedation_notes: str | None = None
    findings: str
    biopsy_taken: bool = False
    recommendation: str | None = None


class ObgynDeliveryCreate(BaseModel):
    admission_id: uuid.UUID
    mother_patient_id: uuid.UUID
    attending_doctor_id: uuid.UUID
    delivery_type: str
    delivery_time: datetime
    gestational_weeks: int
    placenta_status: str | None = None
    estimated_blood_loss_ml: int = 0
    complications: str | None = None


class NeonatologyNewbornCreate(BaseModel):
    delivery_id: uuid.UUID
    newborn_patient_id: uuid.UUID
    birth_weight_g: int
    length_cm: Decimal
    head_circumference_cm: Decimal
    apgar_1min: int = Field(ge=0, le=10)
    apgar_5min: int = Field(ge=0, le=10)
    apgar_10min: int | None = Field(default=None, ge=0, le=10)
    dysmorphic_assessment: str | None = None
    resuscitation_notes: str | None = None
    vitamin_k_given: bool = False
    bcg_given: bool = False


class CardiologyEchoCreate(BaseModel):
    encounter_id: uuid.UUID
    patient_id: uuid.UUID
    lvef_pct: Decimal | None = None
    lvidd_mm: Decimal | None = None
    lvids_mm: Decimal | None = None
    valves_assessment: dict[str, Any] = Field(default_factory=dict)
    wall_motion: str | None = None
    pericardium: str | None = None
    conclusion: str


class PhysiotherapySessionCreate(BaseModel):
    encounter_id: uuid.UUID
    patient_id: uuid.UUID
    therapist_staff_id: uuid.UUID
    modality: str
    rom_measurements: dict[str, Any] = Field(default_factory=dict)
    pain_before: int | None = None
    pain_after: int | None = None
    functional_goals: str | None = None
    session_notes: str | None = None


class NutritionAssessmentCreate(BaseModel):
    encounter_id: uuid.UUID
    patient_id: uuid.UUID
    dietitian_staff_id: uuid.UUID
    bmi: Decimal | None = None
    caloric_target_kcal: int | None = None
    protein_target_g: Decimal | None = None
    malnutrition_score: str | None = None
    diet_prescription: str
    notes: str | None = None


# ------------------------------------------------------------------------------
# Health Insurance, TPA Contracts & Billing
# ------------------------------------------------------------------------------


class InsuranceCompanyCreate(BaseModel):
    code: str
    name_en: str
    name_ar: str
    is_tpa: bool = False
    tax_number: str | None = None
    credit_days: int = 45


class InsurancePlanDeptRuleInput(BaseModel):
    department_location_id: uuid.UUID | None = None
    service_category: str | None = None
    coverage_pct: Decimal = Field(ge=0, le=100)
    copay_pct: Decimal = Field(ge=0, le=100)
    max_limit_per_visit: Decimal | None = None
    requires_approval: bool = False


class InsurancePlanCreate(BaseModel):
    company_id: uuid.UUID
    plan_code: str
    name_en: str
    name_ar: str
    annual_limit: Decimal | None = None
    default_copay_pct: Decimal = Field(default=Decimal("20"), ge=0, le=100)
    requires_preauth_over_amount: Decimal | None = None
    valid_from: date
    valid_to: date
    dept_rules: list[InsurancePlanDeptRuleInput] = Field(default_factory=list)


class PatientInsurancePolicyCreate(BaseModel):
    patient_id: uuid.UUID
    plan_id: uuid.UUID
    policy_number: str
    card_number: str
    member_relation: str = "self"
    valid_from: date
    valid_to: date


class InsurancePreapprovalCreate(BaseModel):
    branch_id: uuid.UUID
    patient_policy_id: uuid.UUID
    encounter_id: uuid.UUID
    requested_amount: Decimal = Field(gt=0)


class InsuranceClaimExportRequest(BaseModel):
    branch_id: uuid.UUID
    company_id: uuid.UUID
    period_from: date
    period_to: date


class InvoiceLineInput(BaseModel):
    clinical_order_id: uuid.UUID | None = None
    service_id: uuid.UUID | None = None
    pharmacy_item_id: uuid.UUID | None = None
    description: str | None = None
    qty: Decimal = Field(default=Decimal("1"), gt=0)
    discount_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    performing_doctor_id: uuid.UUID | None = None
    department_location_id: uuid.UUID | None = None


class InvoiceCreate(BaseModel):
    branch_id: uuid.UUID
    patient_id: uuid.UUID
    encounter_id: uuid.UUID | None = None
    admission_id: uuid.UUID | None = None
    patient_policy_id: uuid.UUID | None = None
    price_list_id: uuid.UUID | None = None
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    lines: list[InvoiceLineInput] = Field(min_length=1)


class InvoiceOut(ORMModel):
    id: uuid.UUID
    invoice_no: str
    patient_id: uuid.UUID
    gross_amount: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    net_amount: Decimal
    patient_share: Decimal
    insurance_share: Decimal
    paid_amount: Decimal
    balance_due: Decimal
    status: str
    journal_entry_id: uuid.UUID | None


class InvoicePaymentCreate(BaseModel):
    branch_id: uuid.UUID
    payment_method: Literal["cash", "card", "bank_transfer", "cheque", "deposit"] = "cash"
    cashbox_id: uuid.UUID | None = None
    bank_account_id: uuid.UUID | None = None
    amount: Decimal = Field(gt=0)


class DoctorCommissionRuleCreate(BaseModel):
    doctor_staff_id: uuid.UUID
    service_id: uuid.UUID | None = None
    service_category: str | None = None
    commission_type: Literal["percentage", "fixed"] = "percentage"
    rate_value: Decimal = Field(ge=0)
    calc_base: Literal["gross", "net_after_discount"] = "net_after_discount"
