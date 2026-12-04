from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.core.schemas import ORMModel


class DepartmentCreate(BaseModel):
    code: str
    name_en: str
    name_ar: str
    location_id: uuid.UUID | None = None
    cost_center_id: uuid.UUID | None = None


class EmployeeCreate(BaseModel):
    branch_id: uuid.UUID
    department_id: uuid.UUID | None = None
    full_name_en: str
    full_name_ar: str
    national_id: str | None = None
    staff_category: Literal["doctor", "nurse", "technician", "pharmacist", "admin"]
    job_title: str
    specialty: str | None = None
    license_number: str | None = None
    phone: str | None = None
    email: str | None = None
    hire_date: date
    bank_name: str | None = None
    bank_iban: str | None = None
    basic_salary: Decimal = Field(default=Decimal("0"), ge=0)


class EmployeeOut(ORMModel):
    id: uuid.UUID
    employee_no: str
    branch_id: uuid.UUID
    department_id: uuid.UUID | None
    full_name_en: str
    full_name_ar: str
    staff_category: str
    job_title: str
    specialty: str | None
    basic_salary: Decimal
    status: str


class ContractCreate(BaseModel):
    employee_id: uuid.UUID
    contract_no: str
    start_date: date
    end_date: date | None = None
    basic_salary: Decimal = Field(ge=0)
    housing_allowance: Decimal = Field(default=Decimal("0"), ge=0)
    transport_allowance: Decimal = Field(default=Decimal("0"), ge=0)
    other_allowances: Decimal = Field(default=Decimal("0"), ge=0)
    overtime_hourly_rate: Decimal = Field(default=Decimal("0"), ge=0)


class ShiftCreate(BaseModel):
    shift_code: str
    name_en: str
    name_ar: str
    start_time: time
    end_time: time
    break_minutes: int = 0


class LeaveRequestCreate(BaseModel):
    employee_id: uuid.UUID
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date
    days_count: Decimal = Field(gt=0)
    reason: str | None = None


class MissionCreate(BaseModel):
    employee_id: uuid.UUID
    destination: str
    start_dt: datetime
    end_dt: datetime
    allowance_amount: Decimal = Field(default=Decimal("0"), ge=0)
    purpose: str | None = None


class PenaltyCreate(BaseModel):
    employee_id: uuid.UUID
    penalty_date: date
    reason: str
    deduction_days: Decimal = Field(default=Decimal("0"), ge=0)
    deduction_amount: Decimal = Field(default=Decimal("0"), ge=0)


class LoanCreate(BaseModel):
    branch_id: uuid.UUID
    employee_id: uuid.UUID
    issue_date: date
    total_amount: Decimal = Field(gt=0)
    installments_count: int = Field(ge=1, le=60)
    start_year: int
    start_month: int = Field(ge=1, le=12)


class PayrollAdjustmentInput(BaseModel):
    employee_id: uuid.UUID
    incentives: Decimal = Field(default=Decimal("0"), ge=0)
    overtime_hours: Decimal = Field(default=Decimal("0"), ge=0)
    tax_deduction: Decimal = Field(default=Decimal("0"), ge=0)


class PayrollRunCreate(BaseModel):
    branch_id: uuid.UUID
    year: int
    month: int = Field(ge=1, le=12)
    adjustments: list[PayrollAdjustmentInput] = Field(default_factory=list)


class PayrollRunOut(ORMModel):
    id: uuid.UUID
    run_no: str
    branch_id: uuid.UUID
    year: int
    month: int
    status: str
    total_gross: Decimal
    total_deductions: Decimal
    total_net: Decimal
    journal_entry_id: uuid.UUID | None
