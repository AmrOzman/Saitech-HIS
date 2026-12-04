from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core_infra.database import get_db_session
from app.modules.core.dependencies import require_app_mode, require_permissions
from app.modules.core.models import User
from app.modules.his.models import (
    Booking,
    MedicalService,
    Patient,
)
from app.modules.his.schemas import (
    AdmissionCreate,
    AdmissionOut,
    BedCreate,
    BedOut,
    BedTransferCreate,
    BookingCreate,
    BookingOut,
    CardiologyEchoCreate,
    ClinicalOrderCreate,
    ClinicalOrderOut,
    DialysisSessionCreate,
    DischargeSummaryCreate,
    DoctorCommissionRuleCreate,
    EncounterCreate,
    EncounterDiagnosisCreate,
    EncounterOut,
    EndoscopyReportCreate,
    IcdCodeCreate,
    IcdCodeOut,
    InsuranceClaimExportRequest,
    InsuranceCompanyCreate,
    InsurancePlanCreate,
    InsurancePreapprovalCreate,
    InvoiceCreate,
    InvoiceOut,
    InvoicePaymentCreate,
    MarAdministerInput,
    MarScheduleCreate,
    MedicalServiceCreate,
    MedicalServiceOut,
    NeonatologyNewbornCreate,
    NutritionAssessmentCreate,
    ObgynDeliveryCreate,
    OphthalmologyExamCreate,
    OtAnesthesiaInput,
    OtConsumableInput,
    OtPreopChecklistInput,
    OtSurgeonNoteInput,
    OtTheatreCreate,
    PacuRecordInput,
    PatientCreate,
    PatientInsurancePolicyCreate,
    PatientOut,
    PhysiotherapySessionCreate,
    PrescriptionCreate,
    PrescriptionOut,
    RoomCreate,
    SurgeryCreate,
    SurgeryOut,
    VitalSignCreate,
    WardCreate,
)
from app.modules.his.services_billing import HisBillingService
from app.modules.his.services_clinical import HisClinicalService

his_router = APIRouter(
    prefix="/his",
    tags=["Hospital Information System (HIS)"],
    dependencies=[Depends(require_app_mode("his"))],
)


# ------------------------------------------------------------------------------
# Reception, Patients, Services & Bookings
# ------------------------------------------------------------------------------


@his_router.get(
    "/patients",
    response_model=list[PatientOut],
    dependencies=[Depends(require_permissions("his.patient.read"))],
)
async def list_patients(
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db_session),
) -> list[PatientOut]:
    stmt = select(Patient).where(Patient.deleted_at.is_(None))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            Patient.mrn.ilike(like)
            | Patient.full_name_en.ilike(like)
            | Patient.full_name_ar.ilike(like)
            | Patient.phone.ilike(like)
            | Patient.national_id.ilike(like)
        )
    rows = (await session.execute(stmt.order_by(Patient.created_at.desc()).limit(limit))).scalars().all()
    return [PatientOut.model_validate(r) for r in rows]


@his_router.post("/patients", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
async def register_patient(
    payload: PatientCreate,
    current_user: User = Depends(require_permissions("his.patient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> PatientOut:
    p = await HisClinicalService.register_patient(session, payload=payload, actor=current_user)
    return PatientOut.model_validate(p)


@his_router.get(
    "/services",
    response_model=list[MedicalServiceOut],
    dependencies=[Depends(require_permissions("his.booking.read"))],
)
async def list_services(session: AsyncSession = Depends(get_db_session)) -> list[MedicalServiceOut]:
    rows = (
        await session.execute(
            select(MedicalService).where(MedicalService.deleted_at.is_(None)).order_by(MedicalService.code)
        )
    ).scalars().all()
    return [MedicalServiceOut.model_validate(r) for r in rows]


@his_router.post("/services", response_model=MedicalServiceOut, status_code=status.HTTP_201_CREATED)
async def create_service(
    payload: MedicalServiceCreate,
    current_user: User = Depends(require_permissions("his.billing.write")),
    session: AsyncSession = Depends(get_db_session),
) -> MedicalServiceOut:
    svc = await HisClinicalService.create_medical_service(
        session, payload=payload, actor=current_user
    )
    return MedicalServiceOut.model_validate(svc)


@his_router.get(
    "/bookings",
    response_model=list[BookingOut],
    dependencies=[Depends(require_permissions("his.booking.read"))],
)
async def list_bookings(session: AsyncSession = Depends(get_db_session)) -> list[BookingOut]:
    rows = (await session.execute(select(Booking).order_by(Booking.appointment_date.desc()))).scalars().all()
    return [BookingOut.model_validate(r) for r in rows]


@his_router.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
async def create_booking(
    payload: BookingCreate,
    current_user: User = Depends(require_permissions("his.booking.write")),
    session: AsyncSession = Depends(get_db_session),
) -> BookingOut:
    b = await HisClinicalService.create_booking(session, payload=payload, actor=current_user)
    return BookingOut.model_validate(b)


@his_router.post("/bookings/{booking_id}/check-in", response_model=BookingOut)
async def check_in_booking(
    booking_id: uuid.UUID,
    current_user: User = Depends(require_permissions("his.booking.write")),
    session: AsyncSession = Depends(get_db_session),
) -> BookingOut:
    b = await HisClinicalService.check_in_booking(session, booking_id=booking_id, actor=current_user)
    return BookingOut.model_validate(b)


# ------------------------------------------------------------------------------
# Physician Desktop: Encounters, ICD, Clinical Orders & e-Prescriptions
# ------------------------------------------------------------------------------


@his_router.post("/encounters", response_model=EncounterOut, status_code=status.HTTP_201_CREATED)
async def create_encounter(
    payload: EncounterCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> EncounterOut:
    enc = await HisClinicalService.create_encounter(session, payload=payload, actor=current_user)
    return EncounterOut.model_validate(enc)


@his_router.post("/icd-codes", response_model=IcdCodeOut, status_code=status.HTTP_201_CREATED)
async def create_icd_code(
    payload: IcdCodeCreate,
    _user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> IcdCodeOut:
    row = await HisClinicalService.create_icd_code(session, payload=payload)
    return IcdCodeOut.model_validate(row)


@his_router.post("/encounters/{encounter_id}/diagnoses", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def add_diagnosis(
    encounter_id: uuid.UUID,
    payload: EncounterDiagnosisCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    diag = await HisClinicalService.add_encounter_diagnosis(
        session, encounter_id=encounter_id, payload=payload, actor=current_user
    )
    return {"id": str(diag.id), "diagnosis_type": diag.diagnosis_type}


@his_router.post("/encounters/{encounter_id}/orders", response_model=dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_clinical_order(
    encounter_id: uuid.UUID,
    payload: ClinicalOrderCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    res = await HisClinicalService.create_clinical_order(
        session, encounter_id=encounter_id, payload=payload, actor=current_user
    )
    return {
        "clinical_order": ClinicalOrderOut.model_validate(res["clinical_order"]),
        "lab_order": res["lab_order"],
    }


@his_router.post("/encounters/{encounter_id}/prescriptions", response_model=PrescriptionOut, status_code=status.HTTP_201_CREATED)
async def create_prescription(
    encounter_id: uuid.UUID,
    payload: PrescriptionCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> PrescriptionOut:
    rx = await HisClinicalService.create_prescription(
        session, encounter_id=encounter_id, payload=payload, actor=current_user
    )
    return PrescriptionOut.model_validate(rx)


# ------------------------------------------------------------------------------
# Inpatient, Wards, Admissions, Vitals & MAR
# ------------------------------------------------------------------------------


@his_router.post("/wards", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_ward(
    payload: WardCreate,
    current_user: User = Depends(require_permissions("his.inpatient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    w = await HisClinicalService.create_ward(session, payload=payload, actor=current_user)
    return {"id": str(w.id), "code": w.code}


@his_router.post("/rooms", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_room(
    payload: RoomCreate,
    current_user: User = Depends(require_permissions("his.inpatient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    r = await HisClinicalService.create_room(session, payload=payload, actor=current_user)
    return {"id": str(r.id), "room_number": r.room_number}


@his_router.post("/beds", response_model=BedOut, status_code=status.HTTP_201_CREATED)
async def create_bed(
    payload: BedCreate,
    current_user: User = Depends(require_permissions("his.inpatient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> BedOut:
    b = await HisClinicalService.create_bed(session, payload=payload, actor=current_user)
    return BedOut.model_validate(b)


@his_router.post("/admissions", response_model=AdmissionOut, status_code=status.HTTP_201_CREATED)
async def admit_patient(
    payload: AdmissionCreate,
    current_user: User = Depends(require_permissions("his.inpatient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> AdmissionOut:
    adm = await HisClinicalService.admit_patient(session, payload=payload, actor=current_user)
    return AdmissionOut.model_validate(adm)


@his_router.post("/admissions/{admission_id}/transfer-bed", response_model=dict[str, str])
async def transfer_bed(
    admission_id: uuid.UUID,
    payload: BedTransferCreate,
    current_user: User = Depends(require_permissions("his.inpatient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    trf = await HisClinicalService.transfer_bed(
        session, admission_id=admission_id, payload=payload, actor=current_user
    )
    return {"id": str(trf.id), "to_bed_id": str(trf.to_bed_id)}


@his_router.post("/admissions/{admission_id}/discharge", response_model=dict[str, str])
async def discharge_patient(
    admission_id: uuid.UUID,
    payload: DischargeSummaryCreate,
    current_user: User = Depends(require_permissions("his.inpatient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    ds = await HisClinicalService.discharge_patient(
        session, admission_id=admission_id, payload=payload, actor=current_user
    )
    return {"id": str(ds.id), "admission_id": str(ds.admission_id)}


@his_router.post("/vitals", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def record_vitals(
    payload: VitalSignCreate,
    current_user: User = Depends(require_permissions("his.inpatient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    v = await HisClinicalService.record_vitals(session, payload=payload, actor=current_user)
    return {"id": str(v.id)}


@his_router.post("/mar/schedules", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def schedule_mar(
    payload: MarScheduleCreate,
    current_user: User = Depends(require_permissions("his.inpatient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    m = await HisClinicalService.schedule_mar(session, payload=payload, actor=current_user)
    return {"id": str(m.id)}


@his_router.post("/mar/schedules/{schedule_id}/administer", response_model=dict[str, str])
async def administer_mar(
    schedule_id: uuid.UUID,
    payload: MarAdministerInput,
    current_user: User = Depends(require_permissions("his.inpatient.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    a = await HisClinicalService.administer_mar(
        session, mar_schedule_id=schedule_id, payload=payload, actor=current_user
    )
    return {"id": str(a.id), "status": a.status}


# ------------------------------------------------------------------------------
# Operating Theatre (OT), Anesthesia, Consumables & PACU
# ------------------------------------------------------------------------------


@his_router.post("/ot/theatres", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_ot_theatre(
    payload: OtTheatreCreate,
    current_user: User = Depends(require_permissions("his.ot.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    t = await HisClinicalService.create_ot_theatre(session, payload=payload, actor=current_user)
    return {"id": str(t.id), "theatre_code": t.theatre_code}


@his_router.post("/ot/surgeries", response_model=SurgeryOut, status_code=status.HTTP_201_CREATED)
async def book_surgery(
    payload: SurgeryCreate,
    current_user: User = Depends(require_permissions("his.ot.write")),
    session: AsyncSession = Depends(get_db_session),
) -> SurgeryOut:
    s = await HisClinicalService.book_surgery(session, payload=payload, actor=current_user)
    return SurgeryOut.model_validate(s)


@his_router.post("/ot/surgeries/{surgery_id}/status", response_model=SurgeryOut)
async def change_surgery_status(
    surgery_id: uuid.UUID,
    new_status: str,
    cancellation_reason: str | None = None,
    current_user: User = Depends(require_permissions("his.ot.write")),
    session: AsyncSession = Depends(get_db_session),
) -> SurgeryOut:
    s = await HisClinicalService.update_surgery_status(
        session,
        surgery_id=surgery_id,
        new_status=new_status,
        cancellation_reason=cancellation_reason,
        actor=current_user,
    )
    return SurgeryOut.model_validate(s)


@his_router.post("/ot/surgeries/{surgery_id}/preop-checklist", response_model=dict[str, str])
async def save_preop_checklist(
    surgery_id: uuid.UUID,
    payload: OtPreopChecklistInput,
    current_user: User = Depends(require_permissions("his.ot.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    c = await HisClinicalService.save_ot_preop_checklist(
        session, surgery_id=surgery_id, payload=payload, actor=current_user
    )
    return {"id": str(c.id)}


@his_router.post("/ot/surgeries/{surgery_id}/anesthesia", response_model=dict[str, str])
async def save_anesthesia(
    surgery_id: uuid.UUID,
    payload: OtAnesthesiaInput,
    current_user: User = Depends(require_permissions("his.ot.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    a = await HisClinicalService.save_ot_anesthesia(
        session, surgery_id=surgery_id, payload=payload, actor=current_user
    )
    return {"id": str(a.id)}


@his_router.post("/ot/surgeries/{surgery_id}/surgeon-notes", response_model=dict[str, str])
async def save_surgeon_note(
    surgery_id: uuid.UUID,
    payload: OtSurgeonNoteInput,
    current_user: User = Depends(require_permissions("his.ot.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    n = await HisClinicalService.save_ot_surgeon_note(
        session, surgery_id=surgery_id, payload=payload, actor=current_user
    )
    return {"id": str(n.id)}


@his_router.post("/ot/surgeries/{surgery_id}/consumables", response_model=dict[str, str])
async def add_ot_consumable(
    surgery_id: uuid.UUID,
    payload: OtConsumableInput,
    current_user: User = Depends(require_permissions("his.ot.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    c = await HisClinicalService.consume_ot_item(
        session, surgery_id=surgery_id, payload=payload, actor=current_user
    )
    return {"id": str(c.id), "gdn_id": str(c.gdn_id)}


@his_router.post("/ot/surgeries/{surgery_id}/pacu", response_model=dict[str, str])
async def save_pacu(
    surgery_id: uuid.UUID,
    payload: PacuRecordInput,
    current_user: User = Depends(require_permissions("his.ot.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    p = await HisClinicalService.save_pacu_record(
        session, surgery_id=surgery_id, payload=payload, actor=current_user
    )
    return {"id": str(p.id)}


# ------------------------------------------------------------------------------
# Toggleable Specialized Clinical Modules
# ------------------------------------------------------------------------------


@his_router.post("/specialties/dialysis", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_dialysis_session(
    payload: DialysisSessionCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    row = await HisClinicalService.create_dialysis_session(
        session, payload=payload, actor=current_user
    )
    return {"id": str(row.id)}


@his_router.post("/specialties/ophthalmology", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_ophthalmology_exam(
    payload: OphthalmologyExamCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    row = await HisClinicalService.create_ophthalmology_exam(
        session, payload=payload, actor=current_user
    )
    return {"id": str(row.id)}


@his_router.post("/specialties/endoscopy", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_endoscopy_report(
    payload: EndoscopyReportCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    row = await HisClinicalService.create_endoscopy_report(
        session, payload=payload, actor=current_user
    )
    return {"id": str(row.id)}


@his_router.post("/specialties/obgyn-deliveries", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_obgyn_delivery(
    payload: ObgynDeliveryCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    row = await HisClinicalService.create_obgyn_delivery(
        session, payload=payload, actor=current_user
    )
    return {"id": str(row.id)}


@his_router.post("/specialties/neonatology", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_neonatology_newborn(
    payload: NeonatologyNewbornCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    row = await HisClinicalService.create_neonatology_newborn(
        session, payload=payload, actor=current_user
    )
    return {"id": str(row.id)}


@his_router.post("/specialties/cardiology-echo", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_cardiology_echo(
    payload: CardiologyEchoCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    row = await HisClinicalService.create_cardiology_echo(
        session, payload=payload, actor=current_user
    )
    return {"id": str(row.id)}


@his_router.post("/specialties/physiotherapy", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_physiotherapy_session(
    payload: PhysiotherapySessionCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    row = await HisClinicalService.create_physiotherapy_session(
        session, payload=payload, actor=current_user
    )
    return {"id": str(row.id)}


@his_router.post("/specialties/nutrition", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_nutrition_assessment(
    payload: NutritionAssessmentCreate,
    current_user: User = Depends(require_permissions("his.encounter.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    row = await HisClinicalService.create_nutrition_assessment(
        session, payload=payload, actor=current_user
    )
    return {"id": str(row.id)}


# ------------------------------------------------------------------------------
# Health Insurance, Split-Billing Invoices & Doctor Commissions
# ------------------------------------------------------------------------------


@his_router.post("/insurance/companies", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_insurance_company(
    payload: InsuranceCompanyCreate,
    current_user: User = Depends(require_permissions("his.insurance.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    c = await HisBillingService.create_insurance_company(
        session, payload=payload, actor=current_user
    )
    return {"id": str(c.id), "code": c.code}


@his_router.post("/insurance/plans", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_insurance_plan(
    payload: InsurancePlanCreate,
    current_user: User = Depends(require_permissions("his.insurance.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    p = await HisBillingService.create_insurance_plan(session, payload=payload, actor=current_user)
    return {"id": str(p.id), "plan_code": p.plan_code}


@his_router.post("/insurance/patient-policies", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def assign_patient_policy(
    payload: PatientInsurancePolicyCreate,
    current_user: User = Depends(require_permissions("his.insurance.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    pol = await HisBillingService.assign_patient_policy(
        session, payload=payload, actor=current_user
    )
    return {"id": str(pol.id), "policy_number": pol.policy_number}


@his_router.post("/insurance/preapprovals", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_preapproval(
    payload: InsurancePreapprovalCreate,
    current_user: User = Depends(require_permissions("his.insurance.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    pa = await HisBillingService.create_preapproval(session, payload=payload, actor=current_user)
    return {"id": str(pa.id), "approval_no": pa.approval_no}


@his_router.post("/insurance/claims/export", response_model=dict[str, Any])
async def export_claims(
    payload: InsuranceClaimExportRequest,
    current_user: User = Depends(require_permissions("his.insurance.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await HisBillingService.export_insurance_claim(
        session, payload=payload, actor=current_user
    )


@his_router.post("/commissions/rules", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_commission_rule(
    payload: DoctorCommissionRuleCreate,
    current_user: User = Depends(require_permissions("his.billing.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    r = await HisBillingService.create_commission_rule(
        session, payload=payload, actor=current_user
    )
    return {"id": str(r.id)}


@his_router.post("/invoices", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
async def create_invoice(
    payload: InvoiceCreate,
    current_user: User = Depends(require_permissions("his.billing.write")),
    session: AsyncSession = Depends(get_db_session),
) -> InvoiceOut:
    inv = await HisBillingService.create_invoice(session, payload=payload, actor=current_user)
    return InvoiceOut.model_validate(inv)


@his_router.post("/invoices/{invoice_id}/payments", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def record_invoice_payment(
    invoice_id: uuid.UUID,
    payload: InvoicePaymentCreate,
    current_user: User = Depends(require_permissions("his.billing.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    pmt = await HisBillingService.record_payment(
        session, invoice_id=invoice_id, payload=payload, actor=current_user
    )
    return {"id": str(pmt.id), "receipt_no": pmt.receipt_no}
