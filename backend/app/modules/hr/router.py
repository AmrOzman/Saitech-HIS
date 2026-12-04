from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core_infra.database import get_db_session
from app.modules.core.dependencies import require_app_mode, require_permissions
from app.modules.core.models import User
from app.modules.hr.models import Employee
from app.modules.hr.schemas import (
    ContractCreate,
    DepartmentCreate,
    EmployeeCreate,
    EmployeeOut,
    LeaveRequestCreate,
    LoanCreate,
    MissionCreate,
    PayrollRunCreate,
    PayrollRunOut,
    PenaltyCreate,
    ShiftCreate,
)
from app.modules.hr.services import HrService

hr_router = APIRouter(
    prefix="/hr",
    tags=["HR & Payroll"],
    dependencies=[Depends(require_app_mode("his"))],
)


@hr_router.post("/departments", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_department(
    payload: DepartmentCreate,
    current_user: User = Depends(require_permissions("hr.employee.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    d = await HrService.create_department(session, payload=payload, actor=current_user)
    return {"id": str(d.id), "code": d.code}


@hr_router.get(
    "/employees",
    response_model=list[EmployeeOut],
    dependencies=[Depends(require_permissions("hr.employee.read"))],
)
async def list_employees(session: AsyncSession = Depends(get_db_session)) -> list[EmployeeOut]:
    rows = (
        await session.execute(
            select(Employee).where(Employee.deleted_at.is_(None)).order_by(Employee.employee_no)
        )
    ).scalars().all()
    return [EmployeeOut.model_validate(r) for r in rows]


@hr_router.post("/employees", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
async def create_employee(
    payload: EmployeeCreate,
    current_user: User = Depends(require_permissions("hr.employee.write")),
    session: AsyncSession = Depends(get_db_session),
) -> EmployeeOut:
    emp = await HrService.create_employee(session, payload=payload, actor=current_user)
    return EmployeeOut.model_validate(emp)


@hr_router.post("/contracts", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_contract(
    payload: ContractCreate,
    current_user: User = Depends(require_permissions("hr.employee.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    c = await HrService.create_contract(session, payload=payload, actor=current_user)
    return {"id": str(c.id), "contract_no": c.contract_no}


@hr_router.post("/shifts", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_shift(
    payload: ShiftCreate,
    current_user: User = Depends(require_permissions("hr.employee.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    s = await HrService.create_shift(session, payload=payload, actor=current_user)
    return {"id": str(s.id), "shift_code": s.shift_code}


@hr_router.post("/leaves", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def request_leave(
    payload: LeaveRequestCreate,
    current_user: User = Depends(require_permissions("hr.employee.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    lr = await HrService.create_leave_request(session, payload=payload, actor=current_user)
    return {"id": str(lr.id), "status": lr.status}


@hr_router.post("/leaves/{leave_id}/decide", response_model=dict[str, str])
async def decide_leave(
    leave_id: uuid.UUID,
    approve: bool,
    current_user: User = Depends(require_permissions("hr.employee.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    lr = await HrService.decide_leave(session, leave_id=leave_id, approve=approve, actor=current_user)
    return {"id": str(lr.id), "status": lr.status}


@hr_router.post("/missions", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_mission(
    payload: MissionCreate,
    current_user: User = Depends(require_permissions("hr.employee.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    m = await HrService.create_mission(session, payload=payload, actor=current_user)
    return {"id": str(m.id)}


@hr_router.post("/penalties", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_penalty(
    payload: PenaltyCreate,
    current_user: User = Depends(require_permissions("hr.employee.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    p = await HrService.create_penalty(session, payload=payload, actor=current_user)
    return {"id": str(p.id)}


@hr_router.post("/loans", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_loan(
    payload: LoanCreate,
    current_user: User = Depends(require_permissions("hr.employee.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    loan = await HrService.create_loan(session, payload=payload, actor=current_user)
    return {"id": str(loan.id), "loan_no": loan.loan_no}


@hr_router.post("/payroll/runs", response_model=PayrollRunOut, status_code=status.HTTP_201_CREATED)
async def run_payroll(
    payload: PayrollRunCreate,
    current_user: User = Depends(require_permissions("hr.payroll.run")),
    session: AsyncSession = Depends(get_db_session),
) -> PayrollRunOut:
    run = await HrService.generate_payroll_run(session, payload=payload, actor=current_user)
    return PayrollRunOut.model_validate(run)


@hr_router.post("/payroll/runs/{run_id}/post", response_model=PayrollRunOut)
async def post_payroll(
    run_id: uuid.UUID,
    current_user: User = Depends(require_permissions("hr.payroll.run")),
    session: AsyncSession = Depends(get_db_session),
) -> PayrollRunOut:
    run = await HrService.post_payroll_to_gl(session, payroll_run_id=run_id, actor=current_user)
    return PayrollRunOut.model_validate(run)


@hr_router.get(
    "/payroll/runs/{run_id}/bank-sheet",
    response_model=dict[str, Any],
    dependencies=[Depends(require_permissions("hr.payroll.run"))],
)
async def bank_transfer_sheet(
    run_id: uuid.UUID, session: AsyncSession = Depends(get_db_session)
) -> dict[str, Any]:
    return await HrService.get_bank_transfer_sheet(session, payroll_run_id=run_id)
