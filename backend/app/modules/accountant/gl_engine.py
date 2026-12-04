from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accountant.models import (
    Account,
    CostCenter,
    FiscalPeriod,
    FiscalYear,
    JournalEntry,
    JournalLine,
    PostingRule,
)
from app.modules.core.services import AuditService, DocumentSequenceService
from app.shared.exceptions import DomainValidationError, NotFoundError, UnbalancedJournalError


@dataclass(slots=True)
class JournalLineSpec:
    account_id: uuid.UUID
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")
    cost_center_id: uuid.UUID | None = None
    partner_type: str | None = None
    partner_id: uuid.UUID | None = None
    memo: str | None = None


class GlPostingService:
    """Shared double-entry General Ledger posting engine used across HIS, Pharmacy, and HR."""

    @staticmethod
    async def resolve_account_id(session: AsyncSession, rule_code: str) -> uuid.UUID:
        rule = (
            await session.execute(
                select(PostingRule).where(
                    PostingRule.rule_code == rule_code,
                    PostingRule.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if rule is None:
            raise NotFoundError(f"GL posting rule '{rule_code}' is not configured")
        return rule.account_id

    @staticmethod
    async def resolve_cost_center_id(
        session: AsyncSession, location_id: uuid.UUID | None
    ) -> uuid.UUID | None:
        if location_id is None:
            return None
        cc = (
            await session.execute(
                select(CostCenter).where(
                    CostCenter.linked_location_id == location_id,
                    CostCenter.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        return cc.id if cc else None

    @staticmethod
    async def resolve_open_period(session: AsyncSession, entry_date: date) -> FiscalPeriod:
        stmt = (
            select(FiscalPeriod)
            .join(FiscalYear, FiscalYear.id == FiscalPeriod.fiscal_year_id)
            .where(
                FiscalPeriod.start_date <= entry_date,
                FiscalPeriod.end_date >= entry_date,
                FiscalPeriod.is_closed.is_(False),
                FiscalYear.is_closed.is_(False),
            )
        )
        period = (await session.execute(stmt)).scalar_one_or_none()
        if period is None:
            raise DomainValidationError(
                f"No open fiscal period covers posting date {entry_date.isoformat()}"
            )
        return period

    @staticmethod
    async def post_journal(
        session: AsyncSession,
        *,
        branch_id: uuid.UUID,
        entry_date: date,
        source_module: str,
        source_doc_type: str | None,
        source_doc_id: uuid.UUID | None,
        description: str,
        lines: list[JournalLineSpec],
        actor_user_id: uuid.UUID,
        commit: bool = False,
    ) -> JournalEntry:
        if len(lines) < 2:
            raise UnbalancedJournalError("Journal entry must have at least 2 lines")

        total_debit = Decimal("0")
        total_credit = Decimal("0")
        for line in lines:
            if line.debit < 0 or line.credit < 0:
                raise UnbalancedJournalError("Debit and credit amounts must be non-negative")
            if line.debit > 0 and line.credit > 0:
                raise UnbalancedJournalError("A single journal line cannot have both debit and credit")
            if line.debit == 0 and line.credit == 0:
                raise UnbalancedJournalError("Journal line must have a non-zero debit or credit")
            total_debit += line.debit
            total_credit += line.credit

        if total_debit != total_credit or total_debit <= Decimal("0"):
            raise UnbalancedJournalError(
                f"Unbalanced journal entry: debit={total_debit}, credit={total_credit}"
            )

        # Ensure target accounts allow direct posting
        account_ids = {line.account_id for line in lines}
        accounts = list(
            (await session.execute(select(Account).where(Account.id.in_(account_ids))))
            .scalars()
            .all()
        )
        acc_map = {a.id: a for a in accounts}
        for aid in account_ids:
            acc = acc_map.get(aid)
            if acc is None or not acc.is_active or not acc.allow_direct_posting:
                raise DomainValidationError(f"Account '{aid}' is inactive or does not allow direct posting")

        period = await GlPostingService.resolve_open_period(session, entry_date)
        entry_no, _ = await DocumentSequenceService.next_number(
            session, branch_id=branch_id, doc_type="JOURNAL"
        )
        now = datetime.now(timezone.utc)
        entry = JournalEntry(
            entry_no=entry_no,
            branch_id=branch_id,
            period_id=period.id,
            entry_date=entry_date,
            source_module=source_module,
            source_doc_type=source_doc_type,
            source_doc_id=source_doc_id,
            description=description,
            status="posted",
            total_debit=total_debit,
            total_credit=total_credit,
            posted_by=actor_user_id,
            posted_at=now,
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        session.add(entry)
        await session.flush()

        for idx, spec in enumerate(lines, start=1):
            session.add(
                JournalLine(
                    journal_entry_id=entry.id,
                    line_no=idx,
                    account_id=spec.account_id,
                    cost_center_id=spec.cost_center_id,
                    debit=spec.debit,
                    credit=spec.credit,
                    partner_type=spec.partner_type,
                    partner_id=spec.partner_id,
                    memo=spec.memo,
                )
            )

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="POST_JOURNAL",
            schema_name="accountant",
            table_name="journal_entries",
            record_id=entry.id,
            new_values={
                "entry_no": entry.entry_no,
                "source_module": source_module,
                "total": str(total_debit),
            },
        )
        if commit:
            await session.commit()
            await session.refresh(entry)
        return entry
