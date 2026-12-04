from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.core.models import HospitalSettings, User
from app.modules.core.services import AuditService, DocumentSequenceService
from app.modules.his.models import (
    Admission,
    Bed,
    BedTransfer,
    Booking,
    CardiologyEchoReport,
    ClinicalOrder,
    DialysisSession,
    DischargeSummary,
    Encounter,
    EncounterDiagnosis,
    EndoscopyReport,
    IcdCode,
    MarAdministration,
    MarSchedule,
    MedicalService,
    NeonatologyNewborn,
    NutritionAssessment,
    ObgynDelivery,
    OphthalmologyExam,
    OtAnesthesiaRecord,
    OtConsumable,
    OtPreopChecklist,
    OtSurgeonNote,
    OtTheatre,
    PacuRecord,
    Patient,
    PhysiotherapySession,
    Prescription,
    PrescriptionItem,
    Room,
    Surgery,
    VitalSign,
    Ward,
)
from app.modules.his.schemas import (
    AdmissionCreate,
    BedCreate,
    BedTransferCreate,
    BookingCreate,
    CardiologyEchoCreate,
    ClinicalOrderCreate,
    DialysisSessionCreate,
    DischargeSummaryCreate,
    EncounterCreate,
    EncounterDiagnosisCreate,
    EndoscopyReportCreate,
    IcdCodeCreate,
    MarAdministerInput,
    MarScheduleCreate,
    MedicalServiceCreate,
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
    PhysiotherapySessionCreate,
    PrescriptionCreate,
    RoomCreate,
    SurgeryCreate,
    VitalSignCreate,
    WardCreate,
)
from app.modules.lis.schemas import LabOrderCreate
from app.modules.lis.services import LisService
from app.modules.pharmacy.models import GDNItem
from app.modules.pharmacy.schemas import GDNCreate, GDNItemInput
from app.modules.pharmacy.services import PharmacyService
from app.shared.exceptions import ConflictError, DomainValidationError, ForbiddenError, NotFoundError


async def ensure_specialty_enabled(session: AsyncSession, module_key: str) -> None:
    """Enforce toggleable specialty configuration from HospitalSettings."""
    settings_row = (
        await session.execute(select(HospitalSettings).where(HospitalSettings.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if settings_row is None:
        return
    enabled = bool(settings_row.enabled_modules.get(module_key, True))
    if not enabled:
        raise ForbiddenError(f"Clinical specialty module '{module_key}' is disabled in Hospital Settings")


class HisClinicalService:
    """Reception, Physician Desktop, Inpatient/MAR, OT/PACU & Toggleable Specialties."""

    @staticmethod
    async def register_patient(
        session: AsyncSession, *, payload: PatientCreate, actor: User
    ) -> Patient:
        mrn, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="MRN"
        )
        patient = Patient(
            mrn=mrn,
            **payload.model_dump(),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(patient)
        await session.flush()
        await AuditService.record(
            session,
            actor_user_id=actor.id,
            action="REGISTER_PATIENT",
            schema_name="his",
            table_name="patients",
            record_id=patient.id,
            new_values={"mrn": patient.mrn},
        )
        await session.commit()
        await session.refresh(patient)
        return patient

    @staticmethod
    async def create_medical_service(
        session: AsyncSession, *, payload: MedicalServiceCreate, actor: User
    ) -> MedicalService:
        dup = (
            await session.execute(select(MedicalService).where(MedicalService.code == payload.code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Service code '{payload.code}' already exists")
        svc = MedicalService(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(svc)
        await session.commit()
        await session.refresh(svc)
        return svc

    @staticmethod
    async def create_booking(
        session: AsyncSession, *, payload: BookingCreate, actor: User
    ) -> Booking:
        booking_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="BOOKING"
        )
        max_q = (
            await session.execute(
                select(func.coalesce(func.max(Booking.queue_number), 0)).where(
                    Booking.doctor_staff_id == payload.doctor_staff_id,
                    Booking.appointment_date == payload.appointment_date,
                )
            )
        ).scalar_one()
        booking = Booking(
            booking_no=booking_no,
            patient_id=payload.patient_id,
            doctor_staff_id=payload.doctor_staff_id,
            clinic_location_id=payload.clinic_location_id,
            appointment_date=payload.appointment_date,
            slot_time=payload.slot_time,
            queue_number=int(max_q) + 1,
            visit_type=payload.visit_type,
            status="booked",
            notes=payload.notes,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(booking)
        await session.commit()
        await session.refresh(booking)
        return booking

    @staticmethod
    async def check_in_booking(
        session: AsyncSession, *, booking_id: uuid.UUID, actor: User
    ) -> Booking:
        booking = (
            await session.execute(select(Booking).where(Booking.id == booking_id))
        ).scalar_one_or_none()
        if booking is None:
            raise NotFoundError("Booking not found")
        booking.status = "checked_in"
        booking.checked_in_at = datetime.now(timezone.utc)
        booking.updated_by = actor.id
        await session.commit()
        await session.refresh(booking)
        return booking

    @staticmethod
    async def create_encounter(
        session: AsyncSession, *, payload: EncounterCreate, actor: User
    ) -> Encounter:
        enc_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="ENCOUNTER"
        )
        enc = Encounter(
            encounter_no=enc_no,
            **payload.model_dump(exclude={"branch_id"}),
            status="open",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(enc)
        if payload.booking_id:
            booking = (
                await session.execute(select(Booking).where(Booking.id == payload.booking_id))
            ).scalar_one_or_none()
            if booking:
                booking.status = "in_consultation"
        await session.commit()
        await session.refresh(enc)
        return enc

    @staticmethod
    async def create_icd_code(
        session: AsyncSession, *, payload: IcdCodeCreate
    ) -> IcdCode:
        icd = IcdCode(**payload.model_dump())
        session.add(icd)
        await session.commit()
        await session.refresh(icd)
        return icd

    @staticmethod
    async def add_encounter_diagnosis(
        session: AsyncSession,
        *,
        encounter_id: uuid.UUID,
        payload: EncounterDiagnosisCreate,
        actor: User,
    ) -> EncounterDiagnosis:
        diag = EncounterDiagnosis(
            encounter_id=encounter_id,
            **payload.model_dump(),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(diag)
        await session.commit()
        await session.refresh(diag)
        return diag

    @staticmethod
    async def create_clinical_order(
        session: AsyncSession,
        *,
        encounter_id: uuid.UUID,
        payload: ClinicalOrderCreate,
        actor: User,
    ) -> dict[str, Any]:
        enc = (
            await session.execute(select(Encounter).where(Encounter.id == encounter_id))
        ).scalar_one_or_none()
        if enc is None:
            raise NotFoundError("Encounter not found")

        order_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="CLINICAL_ORDER"
        )
        co = ClinicalOrder(
            order_no=order_no,
            encounter_id=enc.id,
            patient_id=enc.patient_id,
            ordered_by_doctor_id=enc.doctor_staff_id,
            service_id=payload.service_id,
            order_type=payload.order_type,
            priority=payload.priority,
            status="pending",
            clinical_indication=payload.clinical_indication,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(co)
        await session.commit()
        await session.refresh(co)

        lab_order_out = None
        if payload.order_type == "lab" and payload.lab_test_ids:
            lab_order, _, _ = await LisService.create_lab_order(
                session,
                payload=LabOrderCreate(
                    branch_id=payload.branch_id,
                    patient_id=enc.patient_id,
                    encounter_id=enc.id,
                    clinical_order_id=co.id,
                    priority=payload.priority,
                    test_ids=payload.lab_test_ids,
                ),
                actor_user_id=actor.id,
            )
            lab_order_out = {"id": str(lab_order.id), "lab_no": lab_order.lab_no}

        return {"clinical_order": co, "lab_order": lab_order_out}

    @staticmethod
    async def create_prescription(
        session: AsyncSession,
        *,
        encounter_id: uuid.UUID,
        payload: PrescriptionCreate,
        actor: User,
    ) -> Prescription:
        enc = (
            await session.execute(select(Encounter).where(Encounter.id == encounter_id))
        ).scalar_one_or_none()
        if enc is None:
            raise NotFoundError("Encounter not found")

        rx_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="RX"
        )
        rx = Prescription(
            rx_no=rx_no,
            encounter_id=enc.id,
            patient_id=enc.patient_id,
            doctor_staff_id=enc.doctor_staff_id,
            pharmacy_location_id=payload.pharmacy_location_id,
            status="sent",
            notes=payload.notes,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(rx)
        await session.flush()

        for item in payload.items:
            session.add(PrescriptionItem(prescription_id=rx.id, **item.model_dump()))
        await session.commit()
        await session.refresh(rx)
        return rx

    # --------------------------------------------------------------------------
    # Inpatient, Bed Transfers, Nursing Vitals & MAR
    # --------------------------------------------------------------------------

    @staticmethod
    async def create_ward(session: AsyncSession, *, payload: WardCreate, actor: User) -> Ward:
        w = Ward(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(w)
        await session.commit()
        await session.refresh(w)
        return w

    @staticmethod
    async def create_room(session: AsyncSession, *, payload: RoomCreate, actor: User) -> Room:
        r = Room(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(r)
        await session.commit()
        await session.refresh(r)
        return r

    @staticmethod
    async def create_bed(session: AsyncSession, *, payload: BedCreate, actor: User) -> Bed:
        b = Bed(**payload.model_dump(), status="available", created_by=actor.id, updated_by=actor.id)
        session.add(b)
        await session.commit()
        await session.refresh(b)
        return b

    @staticmethod
    async def admit_patient(
        session: AsyncSession, *, payload: AdmissionCreate, actor: User
    ) -> Admission:
        bed = (await session.execute(select(Bed).where(Bed.id == payload.bed_id))).scalar_one_or_none()
        if bed is None:
            raise NotFoundError("Bed not found")
        if bed.status != "available":
            raise ConflictError(f"Bed '{bed.bed_code}' is not available (status={bed.status})")

        adm_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="ADMISSION"
        )
        adm = Admission(
            admission_no=adm_no,
            patient_id=payload.patient_id,
            admitting_doctor_id=payload.admitting_doctor_id,
            attending_doctor_id=payload.attending_doctor_id,
            current_bed_id=bed.id,
            admission_type=payload.admission_type,
            status="admitted",
            created_by=actor.id,
            updated_by=actor.id,
        )
        bed.status = "occupied"
        bed.updated_by = actor.id
        session.add(adm)
        await session.commit()
        await session.refresh(adm)
        return adm

    @staticmethod
    async def transfer_bed(
        session: AsyncSession, *, admission_id: uuid.UUID, payload: BedTransferCreate, actor: User
    ) -> BedTransfer:
        adm = (
            await session.execute(select(Admission).where(Admission.id == admission_id))
        ).scalar_one_or_none()
        if adm is None or adm.status != "admitted":
            raise DomainValidationError("Active admission not found")

        old_bed = (
            await session.execute(select(Bed).where(Bed.id == adm.current_bed_id))
        ).scalar_one()
        new_bed = (
            await session.execute(select(Bed).where(Bed.id == payload.to_bed_id))
        ).scalar_one_or_none()
        if new_bed is None or new_bed.status != "available":
            raise ConflictError("Target bed is not available")

        old_bed.status = "cleaning"
        new_bed.status = "occupied"
        adm.current_bed_id = new_bed.id
        transfer = BedTransfer(
            admission_id=adm.id,
            from_bed_id=old_bed.id,
            to_bed_id=new_bed.id,
            reason=payload.reason,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(transfer)
        await session.commit()
        await session.refresh(transfer)
        return transfer

    @staticmethod
    async def discharge_patient(
        session: AsyncSession,
        *,
        admission_id: uuid.UUID,
        payload: DischargeSummaryCreate,
        actor: User,
    ) -> DischargeSummary:
        adm = (
            await session.execute(select(Admission).where(Admission.id == admission_id))
        ).scalar_one_or_none()
        if adm is None or adm.status != "admitted":
            raise DomainValidationError("Active admission not found")

        bed = (await session.execute(select(Bed).where(Bed.id == adm.current_bed_id))).scalar_one()
        bed.status = "cleaning"
        adm.status = "discharged"
        adm.discharged_at = datetime.now(timezone.utc)

        summary = DischargeSummary(
            admission_id=adm.id,
            **payload.model_dump(),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(summary)
        await session.commit()
        await session.refresh(summary)
        return summary

    @staticmethod
    async def record_vitals(
        session: AsyncSession, *, payload: VitalSignCreate, actor: User
    ) -> VitalSign:
        v = VitalSign(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(v)
        await session.commit()
        await session.refresh(v)
        return v

    @staticmethod
    async def schedule_mar(
        session: AsyncSession, *, payload: MarScheduleCreate, actor: User
    ) -> MarSchedule:
        m = MarSchedule(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(m)
        await session.commit()
        await session.refresh(m)
        return m

    @staticmethod
    async def administer_mar(
        session: AsyncSession,
        *,
        mar_schedule_id: uuid.UUID,
        payload: MarAdministerInput,
        actor: User,
    ) -> MarAdministration:
        sched = (
            await session.execute(select(MarSchedule).where(MarSchedule.id == mar_schedule_id))
        ).scalar_one_or_none()
        if sched is None:
            raise NotFoundError("MAR schedule item not found")
        sched.status = payload.status
        admin = MarAdministration(
            mar_schedule_id=sched.id,
            batch_id=payload.batch_id,
            administered_by_user_id=actor.id,
            status=payload.status,
            notes=payload.notes,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(admin)
        await session.commit()
        await session.refresh(admin)
        return admin

    # --------------------------------------------------------------------------
    # Operating Theatre (OT), Anesthesia, Consumables Auto-Deduction & PACU
    # --------------------------------------------------------------------------

    @staticmethod
    async def create_ot_theatre(
        session: AsyncSession, *, payload: OtTheatreCreate, actor: User
    ) -> OtTheatre:
        t = OtTheatre(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(t)
        await session.commit()
        await session.refresh(t)
        return t

    @staticmethod
    async def book_surgery(
        session: AsyncSession, *, payload: SurgeryCreate, actor: User
    ) -> Surgery:
        surg_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="SURGERY"
        )
        surg = Surgery(
            surgery_no=surg_no,
            **payload.model_dump(exclude={"branch_id"}),
            status="booked",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(surg)
        await session.commit()
        await session.refresh(surg)
        return surg

    @staticmethod
    async def update_surgery_status(
        session: AsyncSession,
        *,
        surgery_id: uuid.UUID,
        new_status: str,
        cancellation_reason: str | None,
        actor: User,
    ) -> Surgery:
        surg = (
            await session.execute(select(Surgery).where(Surgery.id == surgery_id))
        ).scalar_one_or_none()
        if surg is None:
            raise NotFoundError("Surgery not found")
        surg.status = new_status
        now = datetime.now(timezone.utc)
        if new_status == "in_ot" and surg.actual_start is None:
            surg.actual_start = now
        elif new_status == "completed":
            surg.actual_end = now
        elif new_status == "cancelled":
            surg.cancellation_reason = cancellation_reason
        surg.updated_by = actor.id
        await session.commit()
        await session.refresh(surg)
        return surg

    @staticmethod
    async def save_ot_preop_checklist(
        session: AsyncSession,
        *,
        surgery_id: uuid.UUID,
        payload: OtPreopChecklistInput,
        actor: User,
    ) -> OtPreopChecklist:
        chk = OtPreopChecklist(
            surgery_id=surgery_id,
            checklist_data=payload.checklist_data,
            verified_by_user_id=actor.id,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(chk)
        await session.commit()
        await session.refresh(chk)
        return chk

    @staticmethod
    async def save_ot_anesthesia(
        session: AsyncSession,
        *,
        surgery_id: uuid.UUID,
        payload: OtAnesthesiaInput,
        actor: User,
    ) -> OtAnesthesiaRecord:
        rec = OtAnesthesiaRecord(
            surgery_id=surgery_id,
            **payload.model_dump(),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(rec)
        await session.commit()
        await session.refresh(rec)
        return rec

    @staticmethod
    async def save_ot_surgeon_note(
        session: AsyncSession,
        *,
        surgery_id: uuid.UUID,
        payload: OtSurgeonNoteInput,
        actor: User,
    ) -> OtSurgeonNote:
        note = OtSurgeonNote(
            surgery_id=surgery_id,
            **payload.model_dump(),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(note)
        await session.commit()
        await session.refresh(note)
        return note

    @staticmethod
    async def consume_ot_item(
        session: AsyncSession,
        *,
        surgery_id: uuid.UUID,
        payload: OtConsumableInput,
        actor: User,
    ) -> OtConsumable:
        """Record OT consumable and automatically deduct via FEFO GDN from store."""
        surg = (
            await session.execute(select(Surgery).where(Surgery.id == surgery_id))
        ).scalar_one_or_none()
        if surg is None:
            raise NotFoundError("Surgery not found")

        theatre = (
            await session.execute(select(OtTheatre).where(OtTheatre.id == surg.theatre_id))
        ).scalar_one()

        gdn = await PharmacyService.create_gdn(
            session,
            payload=GDNCreate(
                branch_id=payload.branch_id,
                warehouse_location_id=payload.warehouse_location_id,
                target_location_id=theatre.location_id,
                patient_id=surg.patient_id,
                surgery_id=surg.id,
                items=[GDNItemInput(item_id=payload.pharmacy_item_id, qty=payload.quantity)],
            ),
            actor=actor,
            movement_type="ot_consume",
            commit=False,
        )
        await session.flush()
        gdn_items = list(
            (await session.execute(select(GDNItem).where(GDNItem.gdn_id == gdn.id)))
            .scalars()
            .all()
        )
        created_rows: list[OtConsumable] = []
        for gi in gdn_items:
            cons = OtConsumable(
                surgery_id=surg.id,
                pharmacy_item_id=gi.item_id,
                batch_id=gi.batch_id,
                warehouse_location_id=payload.warehouse_location_id,
                quantity=gi.qty_issued,
                is_included_in_package=payload.is_included_in_package,
                gdn_id=gdn.id,
                created_by=actor.id,
                updated_by=actor.id,
            )
            session.add(cons)
            created_rows.append(cons)
        await session.commit()
        await session.refresh(created_rows[0])
        return created_rows[0]

    @staticmethod
    async def save_pacu_record(
        session: AsyncSession, *, surgery_id: uuid.UUID, payload: PacuRecordInput, actor: User
    ) -> PacuRecord:
        rec = PacuRecord(
            surgery_id=surgery_id,
            **payload.model_dump(),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(rec)
        await session.commit()
        await session.refresh(rec)
        return rec

    # --------------------------------------------------------------------------
    # Toggleable Specialty Clinical Modules
    # --------------------------------------------------------------------------

    @staticmethod
    async def create_dialysis_session(
        session: AsyncSession, *, payload: DialysisSessionCreate, actor: User
    ) -> DialysisSession:
        await ensure_specialty_enabled(session, "dialysis")
        row = DialysisSession(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row

    @staticmethod
    async def create_ophthalmology_exam(
        session: AsyncSession, *, payload: OphthalmologyExamCreate, actor: User
    ) -> OphthalmologyExam:
        await ensure_specialty_enabled(session, "ophthalmology")
        row = OphthalmologyExam(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row

    @staticmethod
    async def create_endoscopy_report(
        session: AsyncSession, *, payload: EndoscopyReportCreate, actor: User
    ) -> EndoscopyReport:
        await ensure_specialty_enabled(session, "endoscopy")
        row = EndoscopyReport(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row

    @staticmethod
    async def create_obgyn_delivery(
        session: AsyncSession, *, payload: ObgynDeliveryCreate, actor: User
    ) -> ObgynDelivery:
        await ensure_specialty_enabled(session, "obgyn_neonatology")
        row = ObgynDelivery(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row

    @staticmethod
    async def create_neonatology_newborn(
        session: AsyncSession, *, payload: NeonatologyNewbornCreate, actor: User
    ) -> NeonatologyNewborn:
        await ensure_specialty_enabled(session, "obgyn_neonatology")
        row = NeonatologyNewborn(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row

    @staticmethod
    async def create_cardiology_echo(
        session: AsyncSession, *, payload: CardiologyEchoCreate, actor: User
    ) -> CardiologyEchoReport:
        await ensure_specialty_enabled(session, "cardiology_echo")
        row = CardiologyEchoReport(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row

    @staticmethod
    async def create_physiotherapy_session(
        session: AsyncSession, *, payload: PhysiotherapySessionCreate, actor: User
    ) -> PhysiotherapySession:
        await ensure_specialty_enabled(session, "physiotherapy")
        row = PhysiotherapySession(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row

    @staticmethod
    async def create_nutrition_assessment(
        session: AsyncSession, *, payload: NutritionAssessmentCreate, actor: User
    ) -> NutritionAssessment:
        await ensure_specialty_enabled(session, "clinical_nutrition")
        row = NutritionAssessment(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row
