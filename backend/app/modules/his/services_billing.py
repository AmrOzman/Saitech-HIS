from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accountant.gl_engine import GlPostingService, JournalLineSpec
from app.modules.accountant.models import BankAccount, Cashbox
from app.modules.core.models import User
from app.modules.core.services import AuditService, DocumentSequenceService
from app.modules.his.models import (
    DoctorCommissionLedger,
    DoctorCommissionRule,
    InsuranceClaim,
    InsuranceClaimItem,
    InsuranceCompany,
    InsurancePlan,
    InsurancePlanDeptRule,
    InsurancePreapproval,
    Invoice,
    InvoiceLine,
    InvoicePayment,
    MedicalService,
    PatientInsurancePolicy,
    PriceListItem,
)
from app.modules.his.schemas import (
    DoctorCommissionRuleCreate,
    InsuranceClaimExportRequest,
    InsuranceCompanyCreate,
    InsurancePlanCreate,
    InsurancePreapprovalCreate,
    InvoiceCreate,
    InvoicePaymentCreate,
    PatientInsurancePolicyCreate,
)
from app.modules.pharmacy.models import PharmacyItem
from app.shared.exceptions import ConflictError, DomainValidationError, NotFoundError


class HisBillingService:
    """Health Insurance / TPA Contracts, Split-Billing Invoices, Payments & Doctor Commissions."""

    @staticmethod
    async def create_insurance_company(
        session: AsyncSession, *, payload: InsuranceCompanyCreate, actor: User
    ) -> InsuranceCompany:
        dup = (
            await session.execute(
                select(InsuranceCompany).where(InsuranceCompany.code == payload.code)
            )
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Insurance company '{payload.code}' already exists")
        ar_acc = await GlPostingService.resolve_account_id(session, "AR_INSURANCE")
        comp = InsuranceCompany(
            **payload.model_dump(),
            receivable_account_id=ar_acc,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(comp)
        await session.commit()
        await session.refresh(comp)
        return comp

    @staticmethod
    async def create_insurance_plan(
        session: AsyncSession, *, payload: InsurancePlanCreate, actor: User
    ) -> InsurancePlan:
        plan = InsurancePlan(
            **payload.model_dump(exclude={"dept_rules"}),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(plan)
        await session.flush()
        for rule in payload.dept_rules:
            session.add(InsurancePlanDeptRule(plan_id=plan.id, **rule.model_dump()))
        await session.commit()
        await session.refresh(plan)
        return plan

    @staticmethod
    async def assign_patient_policy(
        session: AsyncSession, *, payload: PatientInsurancePolicyCreate, actor: User
    ) -> PatientInsurancePolicy:
        pol = PatientInsurancePolicy(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(pol)
        await session.commit()
        await session.refresh(pol)
        return pol

    @staticmethod
    async def create_preapproval(
        session: AsyncSession, *, payload: InsurancePreapprovalCreate, actor: User
    ) -> InsurancePreapproval:
        approval_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="PREAUTH"
        )
        pa = InsurancePreapproval(
            approval_no=approval_no,
            **payload.model_dump(exclude={"branch_id"}),
            status="pending",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(pa)
        await session.commit()
        await session.refresh(pa)
        return pa

    @staticmethod
    async def decide_preapproval(
        session: AsyncSession,
        *,
        preapproval_id: uuid.UUID,
        status: str,
        approved_amount: Decimal,
        reference_code: str | None,
        actor: User,
    ) -> InsurancePreapproval:
        pa = (
            await session.execute(
                select(InsurancePreapproval).where(InsurancePreapproval.id == preapproval_id)
            )
        ).scalar_one_or_none()
        if pa is None:
            raise NotFoundError("Pre-approval not found")
        pa.status = status
        pa.approved_amount = approved_amount
        pa.reference_code = reference_code
        pa.updated_by = actor.id
        await session.commit()
        await session.refresh(pa)
        return pa

    @staticmethod
    async def create_commission_rule(
        session: AsyncSession, *, payload: DoctorCommissionRuleCreate, actor: User
    ) -> DoctorCommissionRule:
        rule = DoctorCommissionRule(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(rule)
        await session.commit()
        await session.refresh(rule)
        return rule

    @staticmethod
    async def _resolve_line_coverage_pct(
        session: AsyncSession,
        *,
        plan: InsurancePlan | None,
        dept_location_id: uuid.UUID | None,
        service_category: str | None,
    ) -> Decimal:
        if plan is None:
            return Decimal("0")
        rules = list(
            (
                await session.execute(
                    select(InsurancePlanDeptRule).where(InsurancePlanDeptRule.plan_id == plan.id)
                )
            )
            .scalars()
            .all()
        )
        for r in rules:
            if dept_location_id and r.department_location_id == dept_location_id:
                return r.coverage_pct
        for r in rules:
            if service_category and r.service_category == service_category:
                return r.coverage_pct
        return max(Decimal("0"), Decimal("100") - plan.default_copay_pct)

    @staticmethod
    async def _resolve_doctor_commission(
        session: AsyncSession,
        *,
        doctor_staff_id: uuid.UUID,
        service: MedicalService | None,
        gross: Decimal,
        net_after_disc: Decimal,
    ) -> tuple[Decimal, Decimal, Decimal]:
        """Return `(base_amount, rate_value, commission_amount)`."""
        rules = list(
            (
                await session.execute(
                    select(DoctorCommissionRule).where(
                        DoctorCommissionRule.doctor_staff_id == doctor_staff_id,
                        DoctorCommissionRule.deleted_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        matched_rule: DoctorCommissionRule | None = None
        if service:
            matched_rule = next((r for r in rules if r.service_id == service.id), None)
            if matched_rule is None:
                matched_rule = next(
                    (r for r in rules if r.service_category == service.category), None
                )
        if matched_rule is None and rules:
            matched_rule = next(
                (r for r in rules if r.service_id is None and r.service_category is None), None
            )

        if matched_rule:
            base = gross if matched_rule.calc_base == "gross" else net_after_disc
            if matched_rule.commission_type == "fixed":
                return base, matched_rule.rate_value, matched_rule.rate_value
            amt = (base * matched_rule.rate_value / Decimal("100")).quantize(Decimal("0.01"))
            return base, matched_rule.rate_value, amt

        if service and service.default_doctor_commission_pct > 0:
            rate = service.default_doctor_commission_pct
            amt = (net_after_disc * rate / Decimal("100")).quantize(Decimal("0.01"))
            return net_after_disc, rate, amt

        return Decimal("0"), Decimal("0"), Decimal("0")

    @staticmethod
    async def create_invoice(
        session: AsyncSession, *, payload: InvoiceCreate, actor: User
    ) -> Invoice:
        """Create split-billed HIS invoice, auto-post GL journal, and accrue doctor commissions."""
        inv_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="INVOICE"
        )

        plan: InsurancePlan | None = None
        company: InsuranceCompany | None = None
        if payload.patient_policy_id:
            policy = (
                await session.execute(
                    select(PatientInsurancePolicy).where(
                        PatientInsurancePolicy.id == payload.patient_policy_id
                    )
                )
            ).scalar_one_or_none()
            if policy is None or not policy.is_active:
                raise NotFoundError("Active patient insurance policy not found")
            plan = (
                await session.execute(select(InsurancePlan).where(InsurancePlan.id == policy.plan_id))
            ).scalar_one()
            company = (
                await session.execute(
                    select(InsuranceCompany).where(InsuranceCompany.id == plan.company_id)
                )
            ).scalar_one()

        inv = Invoice(
            invoice_no=inv_no,
            branch_id=payload.branch_id,
            patient_id=payload.patient_id,
            encounter_id=payload.encounter_id,
            admission_id=payload.admission_id,
            patient_policy_id=payload.patient_policy_id,
            price_list_id=payload.price_list_id,
            status="posted",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(inv)
        await session.flush()

        gross_total = Decimal("0")
        disc_total = Decimal("0")
        tax_total = Decimal("0")
        net_total = Decimal("0")
        patient_share_total = Decimal("0")
        insurance_share_total = Decimal("0")
        rev_by_cc: dict[uuid.UUID | None, Decimal] = {}
        comm_total = Decimal("0")

        for line_in in payload.lines:
            service: MedicalService | None = None
            unit_price = Decimal("0")
            desc = line_in.description or ""
            dept_loc_id = line_in.department_location_id
            svc_cat: str | None = None

            if line_in.service_id:
                service = (
                    await session.execute(
                        select(MedicalService).where(MedicalService.id == line_in.service_id)
                    )
                ).scalar_one_or_none()
                if service is None:
                    raise NotFoundError(f"Service '{line_in.service_id}' not found")
                unit_price = service.base_price
                if payload.price_list_id:
                    pli = (
                        await session.execute(
                            select(PriceListItem).where(
                                PriceListItem.price_list_id == payload.price_list_id,
                                PriceListItem.service_id == service.id,
                            )
                        )
                    ).scalar_one_or_none()
                    if pli:
                        unit_price = pli.unit_price
                desc = desc or service.name_en
                dept_loc_id = dept_loc_id or service.department_location_id
                svc_cat = service.category
            elif line_in.pharmacy_item_id:
                drug = (
                    await session.execute(
                        select(PharmacyItem).where(PharmacyItem.id == line_in.pharmacy_item_id)
                    )
                ).scalar_one_or_none()
                if drug is None:
                    raise NotFoundError(f"Pharmacy item '{line_in.pharmacy_item_id}' not found")
                unit_price = drug.sale_price
                desc = desc or drug.trade_name_en
                svc_cat = "pharmacy"

            line_gross = (line_in.qty * unit_price).quantize(Decimal("0.01"))
            line_disc = (line_gross * line_in.discount_pct / Decimal("100")).quantize(
                Decimal("0.01")
            )
            net_after_disc = line_gross - line_disc
            line_tax = (net_after_disc * payload.tax_rate / Decimal("100")).quantize(Decimal("0.01"))
            line_tot = net_after_disc + line_tax

            cov_pct = await HisBillingService._resolve_line_coverage_pct(
                session, plan=plan, dept_location_id=dept_loc_id, service_category=svc_cat
            )
            ins_share = (line_tot * cov_pct / Decimal("100")).quantize(Decimal("0.01"))
            pat_share = line_tot - ins_share

            gross_total += line_gross
            disc_total += line_disc
            tax_total += line_tax
            net_total += line_tot
            patient_share_total += pat_share
            insurance_share_total += ins_share

            cc_id = await GlPostingService.resolve_cost_center_id(session, dept_loc_id)
            rev_by_cc[cc_id] = rev_by_cc.get(cc_id, Decimal("0")) + net_after_disc

            inv_line = InvoiceLine(
                invoice_id=inv.id,
                clinical_order_id=line_in.clinical_order_id,
                service_id=line_in.service_id,
                pharmacy_item_id=line_in.pharmacy_item_id,
                description=desc,
                qty=line_in.qty,
                unit_price=unit_price,
                discount_pct=line_in.discount_pct,
                discount_amount=line_disc,
                tax_amount=line_tax,
                patient_share=pat_share,
                insurance_share=ins_share,
                line_total=line_tot,
                performing_doctor_id=line_in.performing_doctor_id,
                department_location_id=dept_loc_id,
            )
            session.add(inv_line)
            await session.flush()

            if line_in.performing_doctor_id:
                base_amt, rate_val, comm_amt = await HisBillingService._resolve_doctor_commission(
                    session,
                    doctor_staff_id=line_in.performing_doctor_id,
                    service=service,
                    gross=line_gross,
                    net_after_disc=net_after_disc,
                )
                if comm_amt > 0:
                    comm_total += comm_amt
                    session.add(
                        DoctorCommissionLedger(
                            doctor_staff_id=line_in.performing_doctor_id,
                            invoice_id=inv.id,
                            invoice_line_id=inv_line.id,
                            base_amount=base_amt,
                            commission_rate=rate_val,
                            commission_amount=comm_amt,
                            status="accrued",
                            created_by=actor.id,
                            updated_by=actor.id,
                        )
                    )

        inv.gross_amount = gross_total
        inv.discount_amount = disc_total
        inv.tax_amount = tax_total
        inv.net_amount = net_total
        inv.patient_share = patient_share_total
        inv.insurance_share = insurance_share_total
        inv.balance_due = patient_share_total

        # Auto-post split-billing journal + commission accrual journal
        je_lines: list[JournalLineSpec] = []
        ar_patient_acc = await GlPostingService.resolve_account_id(session, "AR_PATIENT")
        ar_ins_acc = (
            company.receivable_account_id
            if company and company.receivable_account_id
            else await GlPostingService.resolve_account_id(session, "AR_INSURANCE")
        )
        rev_acc = await GlPostingService.resolve_account_id(session, "HIS_REVENUE_DEFAULT")
        tax_acc = await GlPostingService.resolve_account_id(session, "TAX_PAYABLE")

        if patient_share_total > 0:
            je_lines.append(
                JournalLineSpec(
                    account_id=ar_patient_acc,
                    debit=patient_share_total,
                    partner_type="patient",
                    partner_id=inv.patient_id,
                    memo=inv.invoice_no,
                )
            )
        if insurance_share_total > 0:
            je_lines.append(
                JournalLineSpec(
                    account_id=ar_ins_acc,
                    debit=insurance_share_total,
                    partner_type="insurance_company",
                    partner_id=company.id if company else None,
                    memo=inv.invoice_no,
                )
            )
        for cc_id, rev_amt in rev_by_cc.items():
            if rev_amt > 0:
                je_lines.append(
                    JournalLineSpec(
                        account_id=rev_acc,
                        credit=rev_amt,
                        cost_center_id=cc_id,
                        memo=inv.invoice_no,
                    )
                )
        if tax_total > 0:
            je_lines.append(
                JournalLineSpec(account_id=tax_acc, credit=tax_total, memo=inv.invoice_no)
            )

        if comm_total > 0:
            comm_exp = await GlPostingService.resolve_account_id(
                session, "DOCTOR_COMMISSION_EXPENSE"
            )
            comm_pay = await GlPostingService.resolve_account_id(
                session, "DOCTOR_COMMISSION_PAYABLE"
            )
            je_lines.append(
                JournalLineSpec(account_id=comm_exp, debit=comm_total, memo=f"Comm {inv.invoice_no}")
            )
            je_lines.append(
                JournalLineSpec(account_id=comm_pay, credit=comm_total, memo=f"Comm {inv.invoice_no}")
            )

        if je_lines:
            je = await GlPostingService.post_journal(
                session,
                branch_id=payload.branch_id,
                entry_date=datetime.now(timezone.utc).date(),
                source_module="his",
                source_doc_type="INVOICE",
                source_doc_id=inv.id,
                description=f"HIS Invoice {inv.invoice_no}",
                lines=je_lines,
                actor_user_id=actor.id,
            )
            inv.journal_entry_id = je.id

        await AuditService.record(
            session,
            actor_user_id=actor.id,
            action="CREATE_INVOICE",
            schema_name="his",
            table_name="invoices",
            record_id=inv.id,
            new_values={
                "invoice_no": inv.invoice_no,
                "net_amount": str(inv.net_amount),
                "patient_share": str(inv.patient_share),
                "insurance_share": str(inv.insurance_share),
            },
        )
        await session.commit()
        await session.refresh(inv)
        return inv

    @staticmethod
    async def record_payment(
        session: AsyncSession,
        *,
        invoice_id: uuid.UUID,
        payload: InvoicePaymentCreate,
        actor: User,
    ) -> InvoicePayment:
        inv = (
            await session.execute(select(Invoice).where(Invoice.id == invoice_id))
        ).scalar_one_or_none()
        if inv is None:
            raise NotFoundError("Invoice not found")
        if payload.amount > inv.balance_due:
            raise DomainValidationError(
                f"Payment amount ({payload.amount}) exceeds patient balance due ({inv.balance_due})"
            )

        rcp_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="RECEIPT"
        )
        debit_acc_id: uuid.UUID
        if payload.cashbox_id:
            cb = (
                await session.execute(select(Cashbox).where(Cashbox.id == payload.cashbox_id))
            ).scalar_one()
            debit_acc_id = cb.account_id
        elif payload.bank_account_id:
            ba = (
                await session.execute(
                    select(BankAccount).where(BankAccount.id == payload.bank_account_id)
                )
            ).scalar_one()
            debit_acc_id = ba.account_id
        else:
            rule = "BANK_DEFAULT" if payload.payment_method in ("card", "bank_transfer") else "CASH_DEFAULT"
            debit_acc_id = await GlPostingService.resolve_account_id(session, rule)

        ar_patient_acc = await GlPostingService.resolve_account_id(session, "AR_PATIENT")
        pmt = InvoicePayment(
            receipt_no=rcp_no,
            invoice_id=inv.id,
            cashbox_id=payload.cashbox_id,
            bank_account_id=payload.bank_account_id,
            payment_method=payload.payment_method,
            amount=payload.amount,
            cashier_user_id=actor.id,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(pmt)
        await session.flush()

        inv.paid_amount += payload.amount
        inv.balance_due -= payload.amount
        inv.status = "paid" if inv.balance_due == Decimal("0") else "partially_paid"

        je = await GlPostingService.post_journal(
            session,
            branch_id=payload.branch_id,
            entry_date=datetime.now(timezone.utc).date(),
            source_module="his",
            source_doc_type="INVOICE_PAYMENT",
            source_doc_id=pmt.id,
            description=f"Patient Receipt {pmt.receipt_no} for {inv.invoice_no}",
            lines=[
                JournalLineSpec(account_id=debit_acc_id, debit=payload.amount, memo=pmt.receipt_no),
                JournalLineSpec(
                    account_id=ar_patient_acc,
                    credit=payload.amount,
                    partner_type="patient",
                    partner_id=inv.patient_id,
                    memo=inv.invoice_no,
                ),
            ],
            actor_user_id=actor.id,
        )
        pmt.journal_entry_id = je.id
        await session.commit()
        await session.refresh(pmt)
        return pmt

    @staticmethod
    async def export_insurance_claim(
        session: AsyncSession, *, payload: InsuranceClaimExportRequest, actor: User
    ) -> dict[str, Any]:
        """Bundle eligible split-billed invoices into a consolidated Insurance Claim."""
        # Find all policies belonging to this company's plans
        plans = list(
            (
                await session.execute(
                    select(InsurancePlan.id).where(InsurancePlan.company_id == payload.company_id)
                )
            )
            .scalars()
            .all()
        )
        policies = list(
            (
                await session.execute(
                    select(PatientInsurancePolicy.id).where(
                        PatientInsurancePolicy.plan_id.in_(plans)
                    )
                )
            )
            .scalars()
            .all()
        )
        already_claimed = set(
            (await session.execute(select(InsuranceClaimItem.invoice_id))).scalars().all()
        )

        eligible_invoices = list(
            (
                await session.execute(
                    select(Invoice).where(
                        Invoice.patient_policy_id.in_(policies),
                        Invoice.insurance_share > Decimal("0"),
                        Invoice.status != "cancelled",
                    )
                )
            )
            .scalars()
            .all()
        )
        batch_invoices = [
            inv
            for inv in eligible_invoices
            if inv.id not in already_claimed
            and payload.period_from <= inv.issued_at.date() <= payload.period_to
        ]
        if not batch_invoices:
            raise DomainValidationError("No unclaimed insurance invoices found for the selected period")

        claim_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="CLAIM"
        )
        total_claimed = sum((inv.insurance_share for inv in batch_invoices), Decimal("0"))
        claim = InsuranceClaim(
            claim_no=claim_no,
            company_id=payload.company_id,
            period_from=payload.period_from,
            period_to=payload.period_to,
            total_claimed=total_claimed,
            status="exported",
            exported_at=datetime.now(timezone.utc),
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(claim)
        await session.flush()

        export_rows: list[dict[str, Any]] = []
        for inv in batch_invoices:
            session.add(
                InsuranceClaimItem(
                    claim_id=claim.id,
                    invoice_id=inv.id,
                    claimed_amount=inv.insurance_share,
                )
            )
            export_rows.append(
                {
                    "invoice_no": inv.invoice_no,
                    "patient_id": str(inv.patient_id),
                    "gross_amount": str(inv.gross_amount),
                    "patient_share": str(inv.patient_share),
                    "claimed_amount": str(inv.insurance_share),
                }
            )

        await session.commit()
        return {
            "claim_no": claim.claim_no,
            "company_id": str(claim.company_id),
            "total_claimed": str(claim.total_claimed),
            "invoice_count": len(export_rows),
            "items": export_rows,
        }
