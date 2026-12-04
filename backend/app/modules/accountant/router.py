from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core_infra.database import get_db_session
from app.modules.accountant.models import Account, CostCenter, JournalEntry
from app.modules.accountant.schemas import (
    AccountCreate,
    AccountOut,
    BankAccountCreate,
    BankAccountOut,
    CashboxCreate,
    CashboxOut,
    ChequeBookCreate,
    ChequeCreate,
    ChequeOut,
    CostCenterOut,
    FixedAssetCategoryCreate,
    FixedAssetCreate,
    FixedAssetOut,
    JournalEntryCreate,
    JournalEntryOut,
    VoucherCreate,
    VoucherOut,
)
from app.modules.accountant.services import AccountantService
from app.modules.core.dependencies import require_app_mode, require_permissions
from app.modules.core.models import User

accountant_router = APIRouter(
    prefix="/accountant",
    tags=["Accountant (General Ledger & Finance)"],
    dependencies=[Depends(require_app_mode("his", "pharmacy"))],
)


@accountant_router.get(
    "/accounts",
    response_model=list[AccountOut],
    dependencies=[Depends(require_permissions("accountant.coa.read"))],
)
async def list_accounts(session: AsyncSession = Depends(get_db_session)) -> list[AccountOut]:
    rows = (
        await session.execute(select(Account).where(Account.deleted_at.is_(None)).order_by(Account.account_code))
    ).scalars().all()
    return [AccountOut.model_validate(r) for r in rows]


@accountant_router.post("/accounts", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
async def create_account(
    payload: AccountCreate,
    current_user: User = Depends(require_permissions("accountant.coa.write")),
    session: AsyncSession = Depends(get_db_session),
) -> AccountOut:
    acc = await AccountantService.create_account(session, payload=payload, actor=current_user)
    return AccountOut.model_validate(acc)


@accountant_router.get(
    "/cost-centers",
    response_model=list[CostCenterOut],
    dependencies=[Depends(require_permissions("accountant.coa.read"))],
)
async def list_cost_centers(session: AsyncSession = Depends(get_db_session)) -> list[CostCenterOut]:
    rows = (await session.execute(select(CostCenter).order_by(CostCenter.code))).scalars().all()
    return [CostCenterOut.model_validate(r) for r in rows]


@accountant_router.get(
    "/journals",
    response_model=list[JournalEntryOut],
    dependencies=[Depends(require_permissions("accountant.journal.read"))],
)
async def list_journals(session: AsyncSession = Depends(get_db_session)) -> list[JournalEntryOut]:
    rows = (
        await session.execute(select(JournalEntry).order_by(JournalEntry.created_at.desc()))
    ).scalars().all()
    return [JournalEntryOut.model_validate(r) for r in rows]


@accountant_router.post("/journals", response_model=JournalEntryOut, status_code=status.HTTP_201_CREATED)
async def create_manual_journal(
    payload: JournalEntryCreate,
    current_user: User = Depends(require_permissions("accountant.journal.post")),
    session: AsyncSession = Depends(get_db_session),
) -> JournalEntryOut:
    je = await AccountantService.create_manual_journal(
        session, payload=payload, actor=current_user
    )
    return JournalEntryOut.model_validate(je)


@accountant_router.post("/journals/{journal_id}/reverse", response_model=JournalEntryOut)
async def reverse_journal(
    journal_id: uuid.UUID,
    current_user: User = Depends(require_permissions("accountant.journal.post")),
    session: AsyncSession = Depends(get_db_session),
) -> JournalEntryOut:
    rev = await AccountantService.reverse_journal(
        session, journal_id=journal_id, actor=current_user
    )
    return JournalEntryOut.model_validate(rev)


@accountant_router.post("/cashboxes", response_model=CashboxOut, status_code=status.HTTP_201_CREATED)
async def create_cashbox(
    payload: CashboxCreate,
    current_user: User = Depends(require_permissions("accountant.coa.write")),
    session: AsyncSession = Depends(get_db_session),
) -> CashboxOut:
    cb = await AccountantService.create_cashbox(session, payload=payload, actor=current_user)
    return CashboxOut.model_validate(cb)


@accountant_router.post("/bank-accounts", response_model=BankAccountOut, status_code=status.HTTP_201_CREATED)
async def create_bank_account(
    payload: BankAccountCreate,
    current_user: User = Depends(require_permissions("accountant.coa.write")),
    session: AsyncSession = Depends(get_db_session),
) -> BankAccountOut:
    ba = await AccountantService.create_bank_account(session, payload=payload, actor=current_user)
    return BankAccountOut.model_validate(ba)


@accountant_router.post("/vouchers", response_model=VoucherOut, status_code=status.HTTP_201_CREATED)
async def create_voucher(
    payload: VoucherCreate,
    current_user: User = Depends(require_permissions("accountant.journal.post")),
    session: AsyncSession = Depends(get_db_session),
) -> VoucherOut:
    v = await AccountantService.create_voucher(session, payload=payload, actor=current_user)
    return VoucherOut.model_validate(v)


@accountant_router.post("/cheque-books", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_cheque_book(
    payload: ChequeBookCreate,
    current_user: User = Depends(require_permissions("accountant.journal.post")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    b = await AccountantService.create_cheque_book(session, payload=payload, actor=current_user)
    return {"id": str(b.id), "book_code": b.book_code}


@accountant_router.post("/cheques", response_model=ChequeOut, status_code=status.HTTP_201_CREATED)
async def create_cheque(
    payload: ChequeCreate,
    current_user: User = Depends(require_permissions("accountant.journal.post")),
    session: AsyncSession = Depends(get_db_session),
) -> ChequeOut:
    c = await AccountantService.create_cheque(session, payload=payload, actor=current_user)
    return ChequeOut.model_validate(c)


@accountant_router.post("/cheques/{cheque_id}/status", response_model=ChequeOut)
async def transition_cheque(
    cheque_id: uuid.UUID,
    new_status: str,
    current_user: User = Depends(require_permissions("accountant.journal.post")),
    session: AsyncSession = Depends(get_db_session),
) -> ChequeOut:
    c = await AccountantService.transition_cheque_status(
        session, cheque_id=cheque_id, new_status=new_status, actor=current_user
    )
    return ChequeOut.model_validate(c)


@accountant_router.post("/fixed-asset-categories", response_model=dict[str, str], status_code=status.HTTP_201_CREATED)
async def create_asset_category(
    payload: FixedAssetCategoryCreate,
    current_user: User = Depends(require_permissions("accountant.assets.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    cat = await AccountantService.create_fixed_asset_category(
        session, payload=payload, actor=current_user
    )
    return {"id": str(cat.id), "code": cat.code}


@accountant_router.post("/fixed-assets", response_model=FixedAssetOut, status_code=status.HTTP_201_CREATED)
async def create_fixed_asset(
    payload: FixedAssetCreate,
    current_user: User = Depends(require_permissions("accountant.assets.write")),
    session: AsyncSession = Depends(get_db_session),
) -> FixedAssetOut:
    asset = await AccountantService.create_fixed_asset(session, payload=payload, actor=current_user)
    return FixedAssetOut.model_validate(asset)


@accountant_router.post("/fixed-assets/{asset_id}/depreciate", response_model=dict[str, str])
async def depreciate_fixed_asset(
    asset_id: uuid.UUID,
    branch_id: uuid.UUID,
    depr_date: date,
    current_user: User = Depends(require_permissions("accountant.assets.write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    tx = await AccountantService.run_monthly_depreciation(
        session, asset_id=asset_id, branch_id=branch_id, depr_date=depr_date, actor=current_user
    )
    return {"tx_id": str(tx.id), "amount": str(tx.amount), "journal_entry_id": str(tx.journal_entry_id)}


@accountant_router.get(
    "/reports/trial-balance",
    response_model=dict[str, Any],
    dependencies=[Depends(require_permissions("accountant.journal.read"))],
)
async def trial_balance(
    from_date: date | None = None,
    to_date: date | None = None,
    cost_center_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await AccountantService.get_trial_balance(
        session, from_date=from_date, to_date=to_date, cost_center_id=cost_center_id
    )


@accountant_router.get(
    "/reports/income-statement",
    response_model=dict[str, Any],
    dependencies=[Depends(require_permissions("accountant.journal.read"))],
)
async def income_statement(
    from_date: date | None = None,
    to_date: date | None = None,
    cost_center_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await AccountantService.get_income_statement(
        session, from_date=from_date, to_date=to_date, cost_center_id=cost_center_id
    )


@accountant_router.get(
    "/reports/balance-sheet",
    response_model=dict[str, Any],
    dependencies=[Depends(require_permissions("accountant.journal.read"))],
)
async def balance_sheet(
    as_of: date | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await AccountantService.get_balance_sheet(session, as_of=as_of)
