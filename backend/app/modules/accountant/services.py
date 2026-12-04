from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accountant.gl_engine import GlPostingService, JournalLineSpec
from app.modules.accountant.models import (
    Account,
    BankAccount,
    Cashbox,
    Cheque,
    ChequeBook,
    FixedAsset,
    FixedAssetCategory,
    FixedAssetTransaction,
    JournalEntry,
    JournalLine,
    Voucher,
)
from app.modules.accountant.schemas import (
    AccountCreate,
    BankAccountCreate,
    CashboxCreate,
    ChequeBookCreate,
    ChequeCreate,
    FixedAssetCategoryCreate,
    FixedAssetCreate,
    JournalEntryCreate,
    VoucherCreate,
)
from app.modules.core.models import User
from app.modules.core.services import DocumentSequenceService
from app.shared.exceptions import ConflictError, DomainValidationError, NotFoundError


class AccountantService:
    """COA, Vouchers, Cheques, Fixed Assets Depreciation & Financial Statements."""

    @staticmethod
    async def create_account(
        session: AsyncSession, *, payload: AccountCreate, actor: User
    ) -> Account:
        dup = (
            await session.execute(
                select(Account).where(Account.account_code == payload.account_code)
            )
        ).scalar_one_or_none()
        if dup:
            raise ConflictError(f"Account code '{payload.account_code}' already exists")
        acc = Account(**payload.model_dump(), created_by=actor.id, updated_by=actor.id)
        session.add(acc)
        await session.commit()
        await session.refresh(acc)
        return acc

    @staticmethod
    async def create_manual_journal(
        session: AsyncSession, *, payload: JournalEntryCreate, actor: User
    ) -> JournalEntry:
        specs = [
            JournalLineSpec(
                account_id=ln.account_id,
                cost_center_id=ln.cost_center_id,
                debit=ln.debit,
                credit=ln.credit,
                memo=ln.memo,
            )
            for ln in payload.lines
        ]
        return await GlPostingService.post_journal(
            session,
            branch_id=payload.branch_id,
            entry_date=payload.entry_date,
            source_module="manual",
            source_doc_type="MANUAL_JV",
            source_doc_id=None,
            description=payload.description,
            lines=specs,
            actor_user_id=actor.id,
            commit=True,
        )

    @staticmethod
    async def reverse_journal(
        session: AsyncSession, *, journal_id: uuid.UUID, actor: User
    ) -> JournalEntry:
        orig = (
            await session.execute(select(JournalEntry).where(JournalEntry.id == journal_id))
        ).scalar_one_or_none()
        if orig is None:
            raise NotFoundError("Journal entry not found")
        if orig.status != "posted":
            raise DomainValidationError("Only posted journals can be reversed")

        lines = list(
            (
                await session.execute(
                    select(JournalLine).where(JournalLine.journal_entry_id == orig.id)
                )
            )
            .scalars()
            .all()
        )
        rev_specs = [
            JournalLineSpec(
                account_id=ln.account_id,
                cost_center_id=ln.cost_center_id,
                debit=ln.credit,
                credit=ln.debit,
                partner_type=ln.partner_type,
                partner_id=ln.partner_id,
                memo=f"Reversal of {orig.entry_no}",
            )
            for ln in lines
        ]
        rev = await GlPostingService.post_journal(
            session,
            branch_id=orig.branch_id,
            entry_date=date.today(),
            source_module=orig.source_module,
            source_doc_type="REVERSAL",
            source_doc_id=orig.id,
            description=f"Reversal of {orig.entry_no}: {orig.description}",
            lines=rev_specs,
            actor_user_id=actor.id,
            commit=False,
        )
        orig.status = "reversed"
        rev.reversed_entry_id = orig.id
        await session.commit()
        await session.refresh(rev)
        return rev

    @staticmethod
    async def create_cashbox(
        session: AsyncSession, *, payload: CashboxCreate, actor: User
    ) -> Cashbox:
        acc_id = payload.account_id or await GlPostingService.resolve_account_id(
            session, "CASH_DEFAULT"
        )
        cb = Cashbox(
            **payload.model_dump(exclude={"account_id"}),
            account_id=acc_id,
            custodian_user_id=actor.id,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(cb)
        await session.commit()
        await session.refresh(cb)
        return cb

    @staticmethod
    async def create_bank_account(
        session: AsyncSession, *, payload: BankAccountCreate, actor: User
    ) -> BankAccount:
        acc_id = payload.account_id or await GlPostingService.resolve_account_id(
            session, "BANK_DEFAULT"
        )
        ba = BankAccount(
            **payload.model_dump(exclude={"account_id"}),
            account_id=acc_id,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(ba)
        await session.commit()
        await session.refresh(ba)
        return ba

    @staticmethod
    async def create_voucher(
        session: AsyncSession, *, payload: VoucherCreate, actor: User
    ) -> Voucher:
        doc_type = (
            "RECEIPT_VOUCHER" if payload.voucher_type == "receipt" else "PAYMENT_VOUCHER"
        )
        v_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=payload.branch_id, doc_type=doc_type
        )
        if payload.cashbox_id:
            cb = (
                await session.execute(select(Cashbox).where(Cashbox.id == payload.cashbox_id))
            ).scalar_one()
            treasury_acc_id = cb.account_id
        elif payload.bank_account_id:
            ba = (
                await session.execute(
                    select(BankAccount).where(BankAccount.id == payload.bank_account_id)
                )
            ).scalar_one()
            treasury_acc_id = ba.account_id
        else:
            rule = "CASH_DEFAULT" if payload.payment_method == "cash" else "BANK_DEFAULT"
            treasury_acc_id = await GlPostingService.resolve_account_id(session, rule)

        voucher = Voucher(
            voucher_no=v_no,
            **payload.model_dump(),
            status="posted",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(voucher)
        await session.flush()

        lines = (
            [
                JournalLineSpec(account_id=treasury_acc_id, debit=payload.amount, memo=v_no),
                JournalLineSpec(
                    account_id=payload.counterparty_account_id,
                    credit=payload.amount,
                    cost_center_id=payload.cost_center_id,
                    memo=v_no,
                ),
            ]
            if payload.voucher_type == "receipt"
            else [
                JournalLineSpec(
                    account_id=payload.counterparty_account_id,
                    debit=payload.amount,
                    cost_center_id=payload.cost_center_id,
                    memo=v_no,
                ),
                JournalLineSpec(account_id=treasury_acc_id, credit=payload.amount, memo=v_no),
            ]
        )
        je = await GlPostingService.post_journal(
            session,
            branch_id=payload.branch_id,
            entry_date=payload.voucher_date,
            source_module="accountant",
            source_doc_type=doc_type,
            source_doc_id=voucher.id,
            description=f"{payload.voucher_type.title()} Voucher {v_no}: {payload.description}",
            lines=lines,
            actor_user_id=actor.id,
        )
        voucher.journal_entry_id = je.id
        await session.commit()
        await session.refresh(voucher)
        return voucher

    @staticmethod
    async def create_cheque_book(
        session: AsyncSession, *, payload: ChequeBookCreate, actor: User
    ) -> ChequeBook:
        book = ChequeBook(
            **payload.model_dump(),
            next_number=payload.start_number,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(book)
        await session.commit()
        await session.refresh(book)
        return book

    @staticmethod
    async def create_cheque(
        session: AsyncSession, *, payload: ChequeCreate, actor: User
    ) -> Cheque:
        chq = Cheque(
            **payload.model_dump(),
            status="under_collection",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(chq)
        await session.commit()
        await session.refresh(chq)
        return chq

    @staticmethod
    async def transition_cheque_status(
        session: AsyncSession, *, cheque_id: uuid.UUID, new_status: str, actor: User
    ) -> Cheque:
        chq = (await session.execute(select(Cheque).where(Cheque.id == cheque_id))).scalar_one_or_none()
        if chq is None:
            raise NotFoundError("Cheque not found")
        chq.status = new_status
        chq.updated_by = actor.id
        await session.commit()
        await session.refresh(chq)
        return chq

    @staticmethod
    async def create_fixed_asset_category(
        session: AsyncSession, *, payload: FixedAssetCategoryCreate, actor: User
    ) -> FixedAssetCategory:
        asset_acc = payload.asset_account_id or await GlPostingService.resolve_account_id(
            session, "FIXED_ASSET_DEFAULT"
        )
        accum_acc = payload.accum_depr_account_id or await GlPostingService.resolve_account_id(
            session, "ACCUM_DEPR_DEFAULT"
        )
        exp_acc = payload.depr_expense_account_id or await GlPostingService.resolve_account_id(
            session, "DEPRECIATION_EXPENSE"
        )
        cat = FixedAssetCategory(
            **payload.model_dump(
                exclude={"asset_account_id", "accum_depr_account_id", "depr_expense_account_id"}
            ),
            asset_account_id=asset_acc,
            accum_depr_account_id=accum_acc,
            depr_expense_account_id=exp_acc,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(cat)
        await session.commit()
        await session.refresh(cat)
        return cat

    @staticmethod
    async def create_fixed_asset(
        session: AsyncSession, *, payload: FixedAssetCreate, actor: User
    ) -> FixedAsset:
        cat = (
            await session.execute(
                select(FixedAssetCategory).where(FixedAssetCategory.id == payload.category_id)
            )
        ).scalar_one_or_none()
        if cat is None:
            raise NotFoundError("Fixed asset category not found")

        asset = FixedAsset(
            asset_code=payload.asset_code,
            name_en=payload.name_en,
            name_ar=payload.name_ar,
            category_id=payload.category_id,
            cost_center_id=payload.cost_center_id,
            acquisition_date=payload.acquisition_date,
            acquisition_cost=payload.acquisition_cost,
            salvage_value=payload.salvage_value,
            accumulated_depreciation=Decimal("0"),
            net_book_value=payload.acquisition_cost,
            status="active",
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(asset)
        await session.flush()

        credit_acc = payload.credit_account_id or await GlPostingService.resolve_account_id(
            session, "BANK_DEFAULT"
        )
        je = await GlPostingService.post_journal(
            session,
            branch_id=payload.branch_id,
            entry_date=payload.acquisition_date,
            source_module="fixed_assets",
            source_doc_type="ASSET_ADDITION",
            source_doc_id=asset.id,
            description=f"Fixed Asset Acquisition {asset.asset_code}",
            lines=[
                JournalLineSpec(
                    account_id=cat.asset_account_id,
                    debit=asset.acquisition_cost,
                    cost_center_id=asset.cost_center_id,
                ),
                JournalLineSpec(account_id=credit_acc, credit=asset.acquisition_cost),
            ],
            actor_user_id=actor.id,
        )
        session.add(
            FixedAssetTransaction(
                asset_id=asset.id,
                tx_type="addition",
                tx_date=payload.acquisition_date,
                amount=asset.acquisition_cost,
                journal_entry_id=je.id,
                created_by=actor.id,
                updated_by=actor.id,
            )
        )
        await session.commit()
        await session.refresh(asset)
        return asset

    @staticmethod
    async def run_monthly_depreciation(
        session: AsyncSession,
        *,
        asset_id: uuid.UUID,
        branch_id: uuid.UUID,
        depr_date: date,
        actor: User,
    ) -> FixedAssetTransaction:
        asset = (
            await session.execute(select(FixedAsset).where(FixedAsset.id == asset_id))
        ).scalar_one_or_none()
        if asset is None or asset.status != "active":
            raise DomainValidationError("Active fixed asset not found")

        cat = (
            await session.execute(
                select(FixedAssetCategory).where(FixedAssetCategory.id == asset.category_id)
            )
        ).scalar_one()

        depreciable = asset.acquisition_cost - asset.salvage_value
        monthly = (depreciable / Decimal(cat.useful_life_months)).quantize(Decimal("0.01"))
        remaining_depreciable = max(Decimal("0"), asset.net_book_value - asset.salvage_value)
        amount = min(monthly, remaining_depreciable)
        if amount <= 0:
            asset.status = "fully_depreciated"
            raise DomainValidationError("Asset is already fully depreciated")

        asset.accumulated_depreciation += amount
        asset.net_book_value -= amount
        if asset.net_book_value <= asset.salvage_value:
            asset.status = "fully_depreciated"

        je = await GlPostingService.post_journal(
            session,
            branch_id=branch_id,
            entry_date=depr_date,
            source_module="fixed_assets",
            source_doc_type="DEPRECIATION",
            source_doc_id=asset.id,
            description=f"Monthly Depreciation {asset.asset_code}",
            lines=[
                JournalLineSpec(
                    account_id=cat.depr_expense_account_id,
                    debit=amount,
                    cost_center_id=asset.cost_center_id,
                ),
                JournalLineSpec(
                    account_id=cat.accum_depr_account_id,
                    credit=amount,
                    cost_center_id=asset.cost_center_id,
                ),
            ],
            actor_user_id=actor.id,
        )
        tx = FixedAssetTransaction(
            asset_id=asset.id,
            tx_type="depreciation",
            tx_date=depr_date,
            amount=amount,
            journal_entry_id=je.id,
            created_by=actor.id,
            updated_by=actor.id,
        )
        session.add(tx)
        await session.commit()
        await session.refresh(tx)
        return tx

    # --------------------------------------------------------------------------
    # Financial Statements: Trial Balance, Income Statement (P&L), Balance Sheet
    # --------------------------------------------------------------------------

    @staticmethod
    async def get_trial_balance(
        session: AsyncSession,
        *,
        from_date: date | None = None,
        to_date: date | None = None,
        cost_center_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        stmt = (
            select(
                Account.id,
                Account.account_code,
                Account.name_en,
                Account.name_ar,
                Account.account_type,
                func.coalesce(func.sum(JournalLine.debit), 0).label("total_debit"),
                func.coalesce(func.sum(JournalLine.credit), 0).label("total_credit"),
            )
            .join(JournalLine, JournalLine.account_id == Account.id)
            .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
            .where(JournalEntry.status == "posted")
        )
        if from_date:
            stmt = stmt.where(JournalEntry.entry_date >= from_date)
        if to_date:
            stmt = stmt.where(JournalEntry.entry_date <= to_date)
        if cost_center_id:
            stmt = stmt.where(JournalLine.cost_center_id == cost_center_id)

        stmt = stmt.group_by(
            Account.id, Account.account_code, Account.name_en, Account.name_ar, Account.account_type
        ).order_by(Account.account_code)

        rows = (await session.execute(stmt)).all()
        items: list[dict[str, Any]] = []
        grand_debit = Decimal("0")
        grand_credit = Decimal("0")
        for r in rows:
            dr = Decimal(str(r.total_debit))
            cr = Decimal(str(r.total_credit))
            grand_debit += dr
            grand_credit += cr
            items.append(
                {
                    "account_id": str(r.id),
                    "account_code": r.account_code,
                    "name_en": r.name_en,
                    "name_ar": r.name_ar,
                    "account_type": r.account_type,
                    "debit": str(dr),
                    "credit": str(cr),
                    "net_balance": str(dr - cr),
                }
            )
        return {
            "rows": items,
            "total_debit": str(grand_debit),
            "total_credit": str(grand_credit),
            "is_balanced": grand_debit == grand_credit,
        }

    @staticmethod
    async def get_income_statement(
        session: AsyncSession,
        *,
        from_date: date | None = None,
        to_date: date | None = None,
        cost_center_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        tb = await AccountantService.get_trial_balance(
            session, from_date=from_date, to_date=to_date, cost_center_id=cost_center_id
        )
        revenues: list[dict[str, Any]] = []
        expenses: list[dict[str, Any]] = []
        total_rev = Decimal("0")
        total_exp = Decimal("0")
        for row in tb["rows"]:
            dr = Decimal(row["debit"])
            cr = Decimal(row["credit"])
            if row["account_type"] == "revenue":
                amt = cr - dr
                total_rev += amt
                revenues.append({**row, "amount": str(amt)})
            elif row["account_type"] == "expense":
                amt = dr - cr
                total_exp += amt
                expenses.append({**row, "amount": str(amt)})

        return {
            "revenues": revenues,
            "expenses": expenses,
            "total_revenue": str(total_rev),
            "total_expense": str(total_exp),
            "net_income": str(total_rev - total_exp),
        }

    @staticmethod
    async def get_balance_sheet(
        session: AsyncSession, *, as_of: date | None = None
    ) -> dict[str, Any]:
        tb = await AccountantService.get_trial_balance(session, to_date=as_of)
        pnl = await AccountantService.get_income_statement(session, to_date=as_of)
        current_net_income = Decimal(pnl["net_income"])

        assets: list[dict[str, Any]] = []
        liabilities: list[dict[str, Any]] = []
        equity: list[dict[str, Any]] = []
        tot_assets = Decimal("0")
        tot_liab = Decimal("0")
        tot_eq = Decimal("0")

        for row in tb["rows"]:
            dr = Decimal(row["debit"])
            cr = Decimal(row["credit"])
            t = row["account_type"]
            if t == "asset":
                amt = dr - cr
                tot_assets += amt
                assets.append({**row, "balance": str(amt)})
            elif t == "liability":
                amt = cr - dr
                tot_liab += amt
                liabilities.append({**row, "balance": str(amt)})
            elif t == "equity":
                amt = cr - dr
                tot_eq += amt
                equity.append({**row, "balance": str(amt)})

        tot_eq_with_income = tot_eq + current_net_income
        return {
            "assets": assets,
            "liabilities": liabilities,
            "equity": equity,
            "current_net_income": str(current_net_income),
            "total_assets": str(tot_assets),
            "total_liabilities": str(tot_liab),
            "total_equity_and_income": str(tot_eq_with_income),
            "is_balanced": tot_assets == (tot_liab + tot_eq_with_income),
        }
