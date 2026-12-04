from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal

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
    MONEY_TYPE,
    RATE_TYPE,
    AuditedMasterMixin,
    Base,
    LedgerRecordMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Department(AuditedMasterMixin, Base):
    __tablename__ = "departments"
    __table_args__ = ({"schema": "hr"},)

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), nullable=False)
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="SET NULL"), nullable=True
    )
    cost_center_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.cost_centers.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Employee(AuditedMasterMixin, Base):
    """Staff profile for doctors, nurses, lab technicians, pharmacists, and admin."""

    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint(
            "staff_category IN ('doctor', 'nurse', 'technician', 'pharmacist', 'admin')",
            name="valid_staff_category",
        ),
        CheckConstraint(
            "status IN ('active', 'on_leave', 'terminated')", name="valid_emp_status"
        ),
        {"schema": "hr"},
    )

    employee_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.departments.id", ondelete="SET NULL"), nullable=True
    )
    full_name_en: Mapped[str] = mapped_column(String(180), nullable=False)
    full_name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    national_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    staff_category: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    job_title: Mapped[str] = mapped_column(String(120), nullable=False)
    specialty: Mapped[str | None] = mapped_column(String(120), nullable=True)
    license_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(150), nullable=True)
    hire_date: Mapped[date] = mapped_column(Date, nullable=False)
    photo_attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.attachments.id", ondelete="SET NULL"), nullable=True
    )
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bank_iban: Mapped[str | None] = mapped_column(String(64), nullable=True)
    basic_salary: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")


class EmployeeDocument(AuditedMasterMixin, Base):
    __tablename__ = "employee_documents"
    __table_args__ = (
        CheckConstraint(
            "doc_type IN ('contract', 'qualification', 'license', 'id', 'other')",
            name="valid_emp_doc_type",
        ),
        {"schema": "hr"},
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="CASCADE"), nullable=False
    )
    doc_type: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.attachments.id", ondelete="SET NULL"), nullable=True
    )


class Contract(AuditedMasterMixin, Base):
    __tablename__ = "contracts"
    __table_args__ = ({"schema": "hr"},)

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="CASCADE"), nullable=False
    )
    contract_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    basic_salary: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    housing_allowance: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    transport_allowance: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    other_allowances: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    overtime_hourly_rate: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Shift(AuditedMasterMixin, Base):
    __tablename__ = "shifts"
    __table_args__ = ({"schema": "hr"},)

    shift_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(120), nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    break_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class EmployeeShiftRoster(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "employee_shift_rosters"
    __table_args__ = (
        UniqueConstraint("employee_id", "work_date", "shift_id", name="uq_emp_date_shift"),
        {"schema": "hr"},
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="CASCADE"), nullable=False
    )
    shift_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.shifts.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.locations.id", ondelete="SET NULL"), nullable=True
    )
    work_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)


class LeaveType(AuditedMasterMixin, Base):
    __tablename__ = "leave_types"
    __table_args__ = ({"schema": "hr"},)

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(120), nullable=False)
    annual_quota_days: Mapped[int] = mapped_column(Integer, nullable=False, default=21)
    is_paid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class LeaveRequest(LedgerRecordMixin, Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')",
            name="valid_leave_status",
        ),
        {"schema": "hr"},
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    leave_type_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.leave_types.id", ondelete="RESTRICT"), nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_count: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")


class Mission(LedgerRecordMixin, Base):
    __tablename__ = "missions"
    __table_args__ = ({"schema": "hr"},)

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    destination: Mapped[str] = mapped_column(String(200), nullable=False)
    start_dt: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_dt: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    allowance_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")


class DisciplinaryPenalty(LedgerRecordMixin, Base):
    __tablename__ = "disciplinary_penalties"
    __table_args__ = ({"schema": "hr"},)

    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    penalty_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    deduction_days: Mapped[Decimal] = mapped_column(RATE_TYPE, nullable=False, default=Decimal("0"))
    deduction_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    payroll_period_applied: Mapped[str | None] = mapped_column(String(10), nullable=True)


class EmployeeLoan(LedgerRecordMixin, Base):
    __tablename__ = "employee_loans"
    __table_args__ = (
        CheckConstraint("total_amount > 0", name="positive_loan_amount"),
        {"schema": "hr"},
    )

    loan_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    installments_count: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_balance: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    installments: Mapped[list["LoanInstallment"]] = relationship(
        back_populates="loan", cascade="all, delete-orphan"
    )


class LoanInstallment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "loan_installments"
    __table_args__ = ({"schema": "hr"},)

    loan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employee_loans.id", ondelete="CASCADE"), nullable=False
    )
    installment_no: Mapped[int] = mapped_column(Integer, nullable=False)
    due_year: Mapped[int] = mapped_column(Integer, nullable=False)
    due_month: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False)
    is_deducted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payroll_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.payroll_runs.id", ondelete="SET NULL"), nullable=True
    )

    loan: Mapped["EmployeeLoan"] = relationship(back_populates="installments")


class PayrollRun(LedgerRecordMixin, Base):
    __tablename__ = "payroll_runs"
    __table_args__ = (
        UniqueConstraint("branch_id", "year", "month", name="uq_payroll_branch_year_month"),
        CheckConstraint(
            "status IN ('draft', 'calculated', 'approved', 'posted', 'paid')",
            name="valid_payroll_status",
        ),
        {"schema": "hr"},
    )

    run_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("core.branches.id", ondelete="RESTRICT"), nullable=False
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    total_gross: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    total_deductions: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    total_net: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accountant.journal_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )

    items: Mapped[list["PayrollItem"]] = relationship(
        back_populates="payroll_run", cascade="all, delete-orphan"
    )


class PayrollItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payroll_items"
    __table_args__ = (
        UniqueConstraint("payroll_run_id", "employee_id", name="uq_payroll_item_emp"),
        {"schema": "hr"},
    )

    payroll_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.payroll_runs.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hr.employees.id", ondelete="RESTRICT"), nullable=False
    )
    basic_salary: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    allowances: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    incentives: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    overtime_amount: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    doctor_commissions_imported: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    loan_deduction: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    penalty_deduction: Mapped[Decimal] = mapped_column(
        MONEY_TYPE, nullable=False, default=Decimal("0")
    )
    tax_deduction: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    gross_pay: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    net_pay: Mapped[Decimal] = mapped_column(MONEY_TYPE, nullable=False, default=Decimal("0"))
    bank_transfer_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)

    payroll_run: Mapped["PayrollRun"] = relationship(back_populates="items")
