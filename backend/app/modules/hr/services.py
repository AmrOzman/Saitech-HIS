from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accountant.gl_engine import GlPostingService, JournalLineSpec
from app.modules.core.models import User
from app.modules.core.services import AccessControlService, DocumentSequenceService
from app.modules.his.models import DoctorCommissionLedger
from app.modules.hr.models import (
    Contract,
    Department,
    DisciplinaryPenalty,
    Employee,
    EmployeeLoan,
    LeaveRequest,
    LoanInstallment,
    Mission,
    PayrollItem,
    PayrollRun,
    Shift,
)
from app.modules.hr.schemas import (
    ContractCreate,
    DepartmentCreate,
    EmployeeCreate,
    LeaveRequestCreate,
    LoanCreate,
    MissionCreate,
    PayrollRunCreate,
    PenaltyCreate,
    ShiftCreate,
)
from app.shared.exceptions import ConflictError, DomainValidationError, NotFoundError


class HrService:
    """Staff profiles, contracts, shifts, leaves, loans, and payroll with doctor commissions."""

    @staticmethod
    async def create_department(
        session: AsyncSession, *, payload: DepartmentCreate, actor: User
    ) -> Department:
        dup = (
            await session.execute(select(Department).where(Department.code == payload.code))
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Department '{payload.code}' already exists")
        dept = Department(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(dept)
        await session.commit()
        await session.refresh(dept)
        return dept

    @staticmethod
    async def create_employee(
        session: AsyncSession, *, payload: EmployeeCreate, actor: User
    ) -> Employee:
        emp_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="EMPLOYEE"
        )
        emp = Employee(
            employee_no=emp_no,
            **payload.model_dump(),
            status="active",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(emp)
        await session.commit()
        await session.refresh(emp)
        return emp

    @staticmethod
    async def create_contract(
        session: AsyncSession, *, payload: ContractCreate, actor: User
    ) -> Contract:
        old_contracts = list(
            (
                await session.execute(
                    select(Contract).where(
                        Contract.employee_id == payload.employee_id,
                        Contract.is_current.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        for c in old_contracts:
            c.is_current = False

        contract = Contract(
            **payload.model_dump(),
            is_current=True,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(contract)
        await session.commit()
        await session.refresh(contract)
        return contract

    @staticmethod
    async def create_shift(session: AsyncSession, *, payload: ShiftCreate, actor: User) -> Shift:
        s = Shift(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(s)
        await session.commit()
        await session.refresh(s)
        return s

    @staticmethod
    async def create_leave_request(
        session: AsyncSession, *, payload: LeaveRequestCreate, actor: User
    ) -> LeaveRequest:
        lr = LeaveRequest(
            **payload.model_dump(), status="pending", created_by=actor.id, updated_by=actor.id
        )
        session.add(lr)
        await session.commit()
        await session.refresh(lr)
        return lr

    @staticmethod
    async def decide_leave(
        session: AsyncSession, *, leave_id: uuid.UUID, approve: bool, actor: User
    ) -> LeaveRequest:
        await AccessControlService.require_approval_authority(
            session, user=actor, workflow_code="leave_approval", required_level=1
        )
        lr = (
            await session.execute(select(LeaveRequest).where(LeaveRequest.id == leave_id))
        ).scalar_one_or_none()
        if lr is None:
            raise NotFoundError("Leave request not found")
        lr.status = "approved" if approve else "rejected"
        lr.updated_by = actor.id
        await session.commit()
        await session.refresh(lr)
        return lr

    @staticmethod
    async def create_mission(
        session: AsyncSession, *, payload: MissionCreate, actor: User
    ) -> Mission:
        m = Mission(**payload.model_dump(), status="approved", created_by=actor.id, updated_by=actor.id)
        session.add(m)
        await session.commit()
        await session.refresh(m)
        return m

    @staticmethod
    async def create_penalty(
        session: AsyncSession, *, payload: PenaltyCreate, actor: User
    ) -> DisciplinaryPenalty:
        p = DisciplinaryPenalty(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(p)
        await session.commit()
        await session.refresh(p)
        return p

    @staticmethod
    async def create_loan(
        session: AsyncSession, *, payload: LoanCreate, actor: User
    ) -> EmployeeLoan:
        loan_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="LOAN"
        )
        loan = EmployeeLoan(
            loan_no=loan_no,
            employee_id=payload.employee_id,
            issue_date=payload.issue_date,
            total_amount=payload.total_amount,
            installments_count=payload.installments_count,
            remaining_balance=payload.total_amount,
            status="active",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(loan)
        await session.flush()

        base_inst = (payload.total_amount / Decimal(payload.installments_count)).quantize(
            Decimal("0.01")
        )
        allocated = Decimal("0")
        y, m = payload.start_year, payload.start_month
        for idx in range(1, payload.installments_count + 1):
            amt = (
                payload.total_amount - allocated
                if idx == payload.installments_count
                else base_inst
            )
            allocated += amt
            session.add(
                LoanInstallment(
                    loan_id=loan.id,
                    installment_no=idx,
                    due_year=y,
                    due_month=m,
                    amount=amt,
                    is_deducted=False,
                )
            )
            m += 1
            if m > 12:
                m = 1
                y += 1

        await session.commit()
        await session.refresh(loan)
        return loan

    @staticmethod
    async def generate_payroll_run(
        session: AsyncSession, *, payload: PayrollRunCreate, actor: User
    ) -> PayrollRun:
        dup = (
            await session.execute(
                select(PayrollRun).where(
                    PayrollRun.branch_id == payload.branch_id,
                    PayrollRun.year == payload.year,
                    PayrollRun.month == payload.month,
                )
            )
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Payroll run for {payload.year}-{payload.month:02d} already exists")

        run_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type="PAYROLL"
        )
        run = PayrollRun(
            run_no=run_no,
            branch_id=payload.branch_id,
            year=payload.year,
            month=payload.month,
            status="calculated",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(run)
        await session.flush()

        adj_map = {a.employee_id: a for a in payload.adjustments}
        employees = list(
            (
                await session.execute(
                    select(Employee).where(
                        Employee.branch_id == payload.branch_id,
                        Employee.status == "active",
                        Employee.deleted_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        period_tag = f"{payload.year}-{payload.month:02d}"
        tot_gross = Decimal("0")
        tot_ded = Decimal("0")
        tot_net = Decimal("0")

        for emp in employees:
            contract = (
                await session.execute(
                    select(Contract).where(
                        Contract.employee_id == emp.id,
                        Contract.is_current.is_(True),
                        Contract.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()

            basic = contract.basic_salary if contract else emp.basic_salary
            allowances = (
                contract.housing_allowance + contract.transport_allowance + contract.other_allowances
                if contract
                else Decimal("0")
            )
            adj = adj_map.get(emp.id)
            incentives = adj.incentives if adj else Decimal("0")
            overtime_amt = (
                (adj.overtime_hours * contract.overtime_hourly_rate).quantize(Decimal("0.01"))
                if adj and contract
                else Decimal("0")
            )
            tax_ded = adj.tax_deduction if adj else Decimal("0")

            # Import accrued doctor commissions from HIS
            comm_rows = list(
                (
                    await session.execute(
                        select(DoctorCommissionLedger).where(
                            DoctorCommissionLedger.doctor_staff_id == emp.id,
                            DoctorCommissionLedger.status == "accrued",
                        )
                    )
                )
                .scalars()
                .all()
            )
            comm_amt = sum((c.commission_amount for c in comm_rows), Decimal("0"))
            for c in comm_rows:
                c.status = "exported_to_payroll"
                c.payroll_run_id = run.id

            # Deduct due loan installments for (year, month)
            inst_rows = list(
                (
                    await session.execute(
                        select(LoanInstallment)
                        .join(EmployeeLoan, EmployeeLoan.id == LoanInstallment.loan_id)
                        .where(
                            EmployeeLoan.employee_id == emp.id,
                            LoanInstallment.due_year == payload.year,
                            LoanInstallment.due_month == payload.month,
                            LoanInstallment.is_deducted.is_(False),
                        )
                    )
                )
                .scalars()
                .all()
            )
            loan_ded = Decimal("0")
            for inst in inst_rows:
                loan_ded += inst.amount
                inst.is_deducted = True
                inst.payroll_run_id = run.id
                loan = (
                    await session.execute(
                        select(EmployeeLoan).where(EmployeeLoan.id == inst.loan_id)
                    )
                ).scalar_one()
                loan.remaining_balance = max(Decimal("0"), loan.remaining_balance - inst.amount)
                if loan.remaining_balance == Decimal("0"):
                    loan.status = "closed"

            # Deduct unapplied disciplinary penalties
            pen_rows = list(
                (
                    await session.execute(
                        select(DisciplinaryPenalty).where(
                            DisciplinaryPenalty.employee_id == emp.id,
                            DisciplinaryPenalty.payroll_period_applied.is_(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            pen_ded = Decimal("0")
            for p in pen_rows:
                day_val = (basic / Decimal("30") * p.deduction_days).quantize(Decimal("0.01"))
                pen_ded += p.deduction_amount + day_val
                p.payroll_period_applied = period_tag

            gross = basic + allowances + incentives + overtime_amt + comm_amt
            deductions = loan_ded + pen_ded + tax_ded
            net = max(Decimal("0"), gross - deductions)

            tot_gross += gross
            tot_ded += deductions
            tot_net += net

            session.add(
                PayrollItem(
                    payroll_run_id=run.id,
                    employee_id=emp.id,
                    basic_salary=basic,
                    allowances=allowances,
                    incentives=incentives,
                    overtime_amount=overtime_amt,
                    doctor_commissions_imported=comm_amt,
                    loan_deduction=loan_ded,
                    penalty_deduction=pen_ded,
                    tax_deduction=tax_ded,
                    gross_pay=gross,
                    net_pay=net,
                    bank_transfer_ref=emp.bank_iban,
                )
            )

        run.total_gross = tot_gross
        run.total_deductions = tot_ded
        run.total_net = tot_net
        await session.commit()
        await session.refresh(run)
        return run

    @staticmethod
    async def post_payroll_to_gl(
        session: AsyncSession, *, payroll_run_id: uuid.UUID, actor: User
    ) -> PayrollRun:
        run = (
            await session.execute(select(PayrollRun).where(PayrollRun.id == payroll_run_id))
        ).scalar_one_or_none()
        if run is None:
            raise NotFoundError("Payroll run not found")
        if run.status == "posted":
            raise DomainValidationError("Payroll run is already posted")

        items = list(
            (await session.execute(select(PayrollItem).where(PayrollItem.payroll_run_id == run.id)))
            .scalars()
            .all()
        )
        comm_total = sum((i.doctor_commissions_imported for i in items), Decimal("0"))
        salary_expense = run.total_net - comm_total

        pay_exp_acc = await GlPostingService.resolve_account_id(session, "PAYROLL_EXPENSE")
        comm_pay_acc = await GlPostingService.resolve_account_id(
            session, "DOCTOR_COMMISSION_PAYABLE"
        )
        pay_payable_acc = await GlPostingService.resolve_account_id(session, "PAYROLL_PAYABLE")

        je_lines: list[JournalLineSpec] = []
        if salary_expense > 0:
            je_lines.append(
                JournalLineSpec(account_id=pay_exp_acc, debit=salary_expense, memo=run.run_no)
            )
        if comm_total > 0:
            je_lines.append(
                JournalLineSpec(account_id=comm_pay_acc, debit=comm_total, memo=run.run_no)
            )
        if run.total_net > 0:
            je_lines.append(
                JournalLineSpec(account_id=pay_payable_acc, credit=run.total_net, memo=run.run_no)
            )

        if je_lines:
            je = await GlPostingService.post_journal(
                session,
                branch_id=run.branch_id,
                entry_date=date.today(),
                source_module="hr",
                source_doc_type="PAYROLL",
                source_doc_id=run.id,
                description=f"Payroll Posting {run.run_no} ({run.year}-{run.month:02d})",
                lines=je_lines,
                actor_user_id=actor.id,
            )
            run.journal_entry_id = je.id

        # Mark imported doctor commissions as paid
        comm_rows = list(
            (
                await session.execute(
                    select(DoctorCommissionLedger).where(
                        DoctorCommissionLedger.payroll_run_id == run.id
                    )
                )
            )
            .scalars()
            .all()
        )
        for c in comm_rows:
            c.status = "paid"

        run.status = "posted"
        run.updated_by = actor.id
        await session.commit()
        await session.refresh(run)
        return run

    @staticmethod
    async def get_bank_transfer_sheet(
        session: AsyncSession, *, payroll_run_id: uuid.UUID
    ) -> dict[str, Any]:
        run = (
            await session.execute(select(PayrollRun).where(PayrollRun.id == payroll_run_id))
        ).scalar_one_or_none()
        if run is None:
            raise NotFoundError("Payroll run not found")
        items = list(
            (await session.execute(select(PayrollItem).where(PayrollItem.payroll_run_id == run.id)))
            .scalars()
            .all()
        )
        rows: list[dict[str, Any]] = []
        for it in items:
            emp = (
                await session.execute(select(Employee).where(Employee.id == it.employee_id))
            ).scalar_one()
            rows.append(
                {
                    "employee_no": emp.employee_no,
                    "full_name_en": emp.full_name_en,
                    "full_name_ar": emp.full_name_ar,
                    "bank_name": emp.bank_name,
                    "bank_iban": emp.bank_iban,
                    "gross_pay": str(it.gross_pay),
                    "doctor_commissions": str(it.doctor_commissions_imported),
                    "loan_deduction": str(it.loan_deduction),
                    "net_pay": str(it.net_pay),
                }
            )
        return {
            "run_no": run.run_no,
            "period": f"{run.year}-{run.month:02d}",
            "total_net": str(run.total_net),
            "employees": rows,
        }
