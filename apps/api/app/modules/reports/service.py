"""Real-time Financial Reporting, Configurable Mappings, Reconciliation, and Ageing Engine."""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from fastapi import status
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.exceptions import AppError
from app.modules.companies.models import Branch, Company, FinancialYear
from app.modules.ledger.models import JournalEntry, Voucher
from app.modules.masters.models import AccountGroup, CostCentre, Ledger, LedgerOpeningBalance
from app.modules.reports.models import ReportAccountMapping
from app.modules.reports.schemas import (
    AgeingReportResponse,
    AgeingRowResponse,
    BalanceSheetResponse,
    CashFlowLineItemResponse,
    CashFlowMethod,
    CashFlowResponse,
    CostCentreReportResponse,
    CostCentreReportRowResponse,
    DayBookRowResponse,
    FundFlowResponse,
    GroupSummaryResponse,
    GroupSummaryRowResponse,
    LedgerBookEntryResponse,
    LedgerStatementResponse,
    ProfitAndLossResponse,
    ReportAccountMappingResponse,
    ReportAccountMappingUpsertRequest,
    StatementLineItemResponse,
    StatementSectionGroupResponse,
    WorkingCapitalItemResponse,
)

SECTION_LABELS: dict[str, str] = {
    "EQUITY_SHARE_CAPITAL": "Shareholders' Funds — Share Capital",
    "EQUITY_RESERVES": "Shareholders' Funds — Reserves & Surplus",
    "NON_CURRENT_LIABILITY": "Non-Current Liabilities",
    "CURRENT_LIABILITY": "Current Liabilities",
    "NON_CURRENT_ASSET": "Non-Current Assets (Property, Plant & Equipment)",
    "CURRENT_ASSET": "Current Assets",
    "REVENUE_OPERATIONS": "Revenue from Operations (Direct Income)",
    "OTHER_INCOME": "Other / Indirect Income",
    "COST_OF_GOODS_OR_DIRECT_EXPENSE": "Purchases & Direct Expenses",
    "OPERATING_INDIRECT_EXPENSE": "Operating & Indirect Expenses",
    "UNMAPPED": "Unmapped Accounts (Configure Mapping)",
}

# Default mapping metadata for standard seeded account group codes (editable per company)
DEFAULT_GROUP_REPORT_MAPPINGS: dict[str, tuple[str, str, bool]] = {
    "AST": ("CURRENT_ASSET", "OPERATING", False),
    "CUR_AST": ("CURRENT_ASSET", "OPERATING", True),
    "CASH": ("CURRENT_ASSET", "CASH_EQUIVALENT", True),
    "BANK": ("CURRENT_ASSET", "CASH_EQUIVALENT", True),
    "DEBTORS": ("CURRENT_ASSET", "OPERATING", True),
    "ADVANCES": ("CURRENT_ASSET", "OPERATING", True),
    "ITC": ("CURRENT_ASSET", "OPERATING", True),
    "FIX_AST": ("NON_CURRENT_ASSET", "INVESTING", False),
    "LIA": ("CURRENT_LIABILITY", "OPERATING", False),
    "CUR_LIA": ("CURRENT_LIABILITY", "OPERATING", True),
    "CREDITORS": ("CURRENT_LIABILITY", "OPERATING", True),
    "TAX_LIA": ("CURRENT_LIABILITY", "OPERATING", True),
    "PROVISIONS": ("CURRENT_LIABILITY", "OPERATING", True),
    "LT_LIA": ("NON_CURRENT_LIABILITY", "FINANCING", False),
    "EQT": ("EQUITY_RESERVES", "FINANCING", False),
    "CAPITAL": ("EQUITY_SHARE_CAPITAL", "FINANCING", False),
    "RESERVES": ("EQUITY_RESERVES", "FINANCING", False),
    "INC": ("REVENUE_OPERATIONS", "OPERATING", False),
    "DIR_INC": ("REVENUE_OPERATIONS", "OPERATING", False),
    "SALES": ("REVENUE_OPERATIONS", "OPERATING", False),
    "IND_INC": ("OTHER_INCOME", "OPERATING", False),
    "EXP": ("OPERATING_INDIRECT_EXPENSE", "OPERATING", False),
    "DIR_EXP": ("COST_OF_GOODS_OR_DIRECT_EXPENSE", "OPERATING", False),
    "PURCHASE": ("COST_OF_GOODS_OR_DIRECT_EXPENSE", "OPERATING", False),
    "IND_EXP": ("OPERATING_INDIRECT_EXPENSE", "OPERATING", False),
}


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"))


def seed_default_report_mappings(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
) -> int:
    """Idempotently seed editable report mappings for standard account groups."""
    groups = list(
        db.scalars(
            select(AccountGroup).where(
                AccountGroup.organization_id == organization_id,
                AccountGroup.company_id == company_id,
            )
        ).all()
    )
    existing_group_ids = set(
        db.scalars(
            select(ReportAccountMapping.account_group_id).where(
                ReportAccountMapping.company_id == company_id,
                ReportAccountMapping.account_group_id.is_not(None),
            )
        ).all()
    )
    created = 0
    for grp in groups:
        if grp.id in existing_group_ids:
            continue
        spec = DEFAULT_GROUP_REPORT_MAPPINGS.get(grp.code)
        if spec is None:
            continue
        section, cf_act, is_wc = spec
        db.add(
            ReportAccountMapping(
                organization_id=organization_id,
                company_id=company_id,
                account_group_id=grp.id,
                ledger_id=None,
                statement_section=section,
                cash_flow_activity=cf_act,
                is_working_capital=is_wc,
            )
        )
        created += 1
    db.flush()
    return created


def list_report_mappings(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
) -> list[ReportAccountMappingResponse]:
    """List all configured statement & cash-flow mappings for a company."""
    rows = list(
        db.scalars(
            select(ReportAccountMapping).where(
                ReportAccountMapping.organization_id == organization_id,
                ReportAccountMapping.company_id == company_id,
            )
        ).all()
    )
    groups_by_id = {
        g.id: g
        for g in db.scalars(select(AccountGroup).where(AccountGroup.company_id == company_id)).all()
    }
    ledgers_by_id = {
        l.id: l
        for l in db.scalars(select(Ledger).where(Ledger.company_id == company_id)).all()
    }
    output: list[ReportAccountMappingResponse] = []
    for row in rows:
        grp = groups_by_id.get(row.account_group_id) if row.account_group_id else None
        led = ledgers_by_id.get(row.ledger_id) if row.ledger_id else None
        output.append(
            ReportAccountMappingResponse(
                id=row.id,
                account_group_id=row.account_group_id,
                account_group_code=grp.code if grp else None,
                account_group_name=grp.name if grp else None,
                ledger_id=row.ledger_id,
                ledger_code=led.code if led else None,
                ledger_name=led.name if led else None,
                statement_section=row.statement_section,  # type: ignore[arg-type]
                cash_flow_activity=row.cash_flow_activity,  # type: ignore[arg-type]
                is_working_capital=row.is_working_capital,
            )
        )
    return output


def upsert_report_mapping(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: ReportAccountMappingUpsertRequest,
    request_id: str | None,
    ip_address: str | None,
) -> ReportAccountMappingResponse:
    """Create or update a configurable statement/cash-flow mapping for a group or ledger."""
    grp: AccountGroup | None = None
    led: Ledger | None = None
    if payload.account_group_id is not None:
        grp = db.scalar(
            select(AccountGroup).where(
                AccountGroup.id == payload.account_group_id,
                AccountGroup.organization_id == ctx.organization.id,
                AccountGroup.company_id == company.id,
            )
        )
        if grp is None:
            raise AppError(
                code="ACCOUNT_GROUP_NOT_FOUND",
                message="Account group not found in this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        existing = db.scalar(
            select(ReportAccountMapping).where(
                ReportAccountMapping.company_id == company.id,
                ReportAccountMapping.account_group_id == grp.id,
            )
        )
    else:
        led = db.scalar(
            select(Ledger).where(
                Ledger.id == payload.ledger_id,
                Ledger.organization_id == ctx.organization.id,
                Ledger.company_id == company.id,
            )
        )
        if led is None:
            raise AppError(
                code="LEDGER_NOT_FOUND",
                message="Ledger not found in this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        existing = db.scalar(
            select(ReportAccountMapping).where(
                ReportAccountMapping.company_id == company.id,
                ReportAccountMapping.ledger_id == led.id,
            )
        )

    if existing is None:
        mapping = ReportAccountMapping(
            organization_id=ctx.organization.id,
            company_id=company.id,
            account_group_id=payload.account_group_id,
            ledger_id=payload.ledger_id,
            statement_section=payload.statement_section,
            cash_flow_activity=payload.cash_flow_activity,
            is_working_capital=payload.is_working_capital,
        )
        db.add(mapping)
    else:
        mapping = existing
        mapping.statement_section = payload.statement_section
        mapping.cash_flow_activity = payload.cash_flow_activity
        mapping.is_working_capital = payload.is_working_capital

    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="report_mapping.upserted",
        entity_type="report_account_mapping",
        entity_id=str(mapping.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "account_group": grp.code if grp else None,
            "ledger": led.code if led else None,
            "statement_section": mapping.statement_section,
            "cash_flow_activity": mapping.cash_flow_activity,
            "is_working_capital": mapping.is_working_capital,
        },
    )
    db.commit()
    db.refresh(mapping)
    return ReportAccountMappingResponse(
        id=mapping.id,
        account_group_id=mapping.account_group_id,
        account_group_code=grp.code if grp else None,
        account_group_name=grp.name if grp else None,
        ledger_id=mapping.ledger_id,
        ledger_code=led.code if led else None,
        ledger_name=led.name if led else None,
        statement_section=mapping.statement_section,  # type: ignore[arg-type]
        cash_flow_activity=mapping.cash_flow_activity,  # type: ignore[arg-type]
        is_working_capital=mapping.is_working_capital,
    )


def _resolve_fy(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None,
) -> FinancialYear:
    target_id = financial_year_id or (ctx.financial_year.id if ctx.financial_year else None)
    if target_id is not None:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.id == target_id,
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
        )
    else:
        fy = db.scalar(
            select(FinancialYear)
            .where(
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
            .order_by(FinancialYear.is_default.desc(), FinancialYear.start_date.desc())
        )
    if fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message="Financial year not found for this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return fy


def _validate_branch_and_cost_centre_filters(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    branch_id: uuid.UUID | None,
    cost_centre_id: uuid.UUID | None,
) -> None:
    if branch_id is not None:
        b = db.scalar(
            select(Branch.id).where(
                Branch.id == branch_id,
                Branch.organization_id == ctx.organization.id,
                Branch.company_id == company.id,
            )
        )
        if b is None:
            raise AppError(
                code="BRANCH_NOT_FOUND",
                message="Branch filter does not belong to this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
    if cost_centre_id is not None:
        cc = db.scalar(
            select(CostCentre.id).where(
                CostCentre.id == cost_centre_id,
                CostCentre.organization_id == ctx.organization.id,
                CostCentre.company_id == company.id,
            )
        )
        if cc is None:
            raise AppError(
                code="COST_CENTRE_NOT_FOUND",
                message="Cost centre filter does not belong to this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )


def _resolve_mappings_index(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
) -> tuple[dict[uuid.UUID, AccountGroup], dict[uuid.UUID, tuple[str, str, bool]]]:
    groups = {
        g.id: g
        for g in db.scalars(
            select(AccountGroup).where(
                AccountGroup.organization_id == organization_id,
                AccountGroup.company_id == company_id,
            )
        ).all()
    }
    mappings = list(
        db.scalars(
            select(ReportAccountMapping).where(
                ReportAccountMapping.organization_id == organization_id,
                ReportAccountMapping.company_id == company_id,
            )
        ).all()
    )
    by_ledger: dict[uuid.UUID, tuple[str, str, bool]] = {}
    by_group: dict[uuid.UUID, tuple[str, str, bool]] = {}
    for m in mappings:
        val = (m.statement_section, m.cash_flow_activity, m.is_working_capital)
        if m.ledger_id is not None:
            by_ledger[m.ledger_id] = val
        elif m.account_group_id is not None:
            by_group[m.account_group_id] = val

    ledgers = list(
        db.scalars(
            select(Ledger).where(
                Ledger.organization_id == organization_id,
                Ledger.company_id == company_id,
            )
        ).all()
    )
    resolved: dict[uuid.UUID, tuple[str, str, bool]] = {}
    for ledger in ledgers:
        if ledger.id in by_ledger:
            resolved[ledger.id] = by_ledger[ledger.id]
            continue
        cursor_grp_id: uuid.UUID | None = ledger.account_group_id
        visited: set[uuid.UUID] = set()
        found: tuple[str, str, bool] | None = None
        while cursor_grp_id is not None and cursor_grp_id not in visited:
            visited.add(cursor_grp_id)
            if cursor_grp_id in by_group:
                found = by_group[cursor_grp_id]
                break
            grp = groups.get(cursor_grp_id)
            cursor_grp_id = grp.parent_id if grp else None
        resolved[ledger.id] = found if found is not None else ("UNMAPPED", "OPERATING", False)
    return groups, resolved


@dataclass(slots=True)
class LedgerPeriodMovement:
    """Exact Decimal opening, period, and closing balances for a single ledger."""

    ledger: Ledger
    opening_signed: Decimal
    period_debit: Decimal
    period_credit: Decimal
    closing_signed: Decimal


def _compute_ledger_movements(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    fy: FinancialYear,
    from_date: date,
    to_date: date,
    branch_id: uuid.UUID | None = None,
    cost_centre_id: uuid.UUID | None = None,
) -> list[LedgerPeriodMovement]:
    """Compute exact Decimal opening, period, and closing movements reconciled to JournalEntry."""
    ledgers = list(
        db.scalars(
            select(Ledger)
            .options(joinedload(Ledger.account_group))
            .where(
                Ledger.organization_id == ctx.organization.id,
                Ledger.company_id == company.id,
            )
            .order_by(asc(Ledger.code))
        ).all()
    )

    obs_by_ledger: dict[uuid.UUID, Decimal] = {}
    if branch_id is None and cost_centre_id is None:
        for ob in db.scalars(
            select(LedgerOpeningBalance).where(
                LedgerOpeningBalance.organization_id == ctx.organization.id,
                LedgerOpeningBalance.company_id == company.id,
                LedgerOpeningBalance.financial_year_id == fy.id,
            )
        ).all():
            amt = Decimal(ob.amount).quantize(Decimal("0.0001"))
            obs_by_ledger[ob.ledger_id] = amt if ob.direction == "DEBIT" else -amt

    base_filters = [
        JournalEntry.organization_id == ctx.organization.id,
        JournalEntry.company_id == company.id,
        JournalEntry.financial_year_id == fy.id,
    ]
    if branch_id is not None:
        base_filters.append(JournalEntry.branch_id == branch_id)
    if cost_centre_id is not None:
        base_filters.append(JournalEntry.cost_centre_id == cost_centre_id)

    pre_net: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    if from_date > fy.start_date:
        for row in db.execute(
            select(
                JournalEntry.ledger_id,
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            )
            .where(
                *base_filters,
                JournalEntry.entry_date >= fy.start_date,
                JournalEntry.entry_date < from_date,
            )
            .group_by(JournalEntry.ledger_id)
        ).all():
            pre_net[row[0]] = _q4(Decimal(str(row[1]))) - _q4(Decimal(str(row[2])))

    period_totals: dict[uuid.UUID, tuple[Decimal, Decimal]] = {}
    for row in db.execute(
        select(
            JournalEntry.ledger_id,
            func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
            func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
        )
        .where(
            *base_filters,
            JournalEntry.entry_date >= from_date,
            JournalEntry.entry_date <= to_date,
        )
        .group_by(JournalEntry.ledger_id)
    ).all():
        period_totals[row[0]] = (_q4(Decimal(str(row[1]))), _q4(Decimal(str(row[2]))))

    movements: list[LedgerPeriodMovement] = []
    for ledger in ledgers:
        opening_signed = obs_by_ledger.get(ledger.id, Decimal("0.0000")) + pre_net[ledger.id]
        per_dr, per_cr = period_totals.get(ledger.id, (Decimal("0.0000"), Decimal("0.0000")))
        closing_signed = opening_signed + per_dr - per_cr
        movements.append(
            LedgerPeriodMovement(
                ledger=ledger,
                opening_signed=opening_signed,
                period_debit=per_dr,
                period_credit=per_cr,
                closing_signed=closing_signed,
            )
        )
    return movements


def get_profit_and_loss(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    comparative_fy_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    cost_centre_id: uuid.UUID | None = None,
) -> ProfitAndLossResponse:
    """Build Indian Schedule III compatible Profit & Loss statement reconciled to GL."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    _validate_branch_and_cost_centre_filters(
        db, ctx=ctx, company=company, branch_id=branch_id, cost_centre_id=cost_centre_id
    )
    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    _, mappings = _resolve_mappings_index(
        db, organization_id=ctx.organization.id, company_id=company.id
    )
    movements = _compute_ledger_movements(
        db,
        ctx=ctx,
        company=company,
        fy=fy,
        from_date=eff_from,
        to_date=eff_to,
        branch_id=branch_id,
        cost_centre_id=cost_centre_id,
    )

    comp_fy: FinancialYear | None = None
    comp_map: dict[uuid.UUID, Decimal] = {}
    if comparative_fy_id is not None:
        comp_fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=comparative_fy_id)
        for m in _compute_ledger_movements(
            db,
            ctx=ctx,
            company=company,
            fy=comp_fy,
            from_date=comp_fy.start_date,
            to_date=comp_fy.end_date,
            branch_id=branch_id,
            cost_centre_id=cost_centre_id,
        ):
            comp_map[m.ledger.id] = m.period_debit - m.period_credit

    income_buckets: dict[str, list[StatementLineItemResponse]] = defaultdict(list)
    expense_buckets: dict[str, list[StatementLineItemResponse]] = defaultdict(list)

    total_direct_income = Decimal("0.0000")
    total_direct_expense = Decimal("0.0000")
    total_income = Decimal("0.0000")
    total_expense = Decimal("0.0000")
    comp_net_profit = Decimal("0.0000") if comp_fy else None

    for m in movements:
        cls = m.ledger.account_group.classification
        if cls not in ("INCOME", "EXPENSE"):
            continue
        section, _, _ = mappings[m.ledger.id]
        period_signed = m.period_debit - m.period_credit
        if period_signed == Decimal("0") and (
            comp_fy is None or comp_map.get(m.ledger.id, Decimal("0")) == Decimal("0")
        ):
            continue

        if cls == "INCOME":
            amount = -period_signed
            comp_amt = -comp_map.get(m.ledger.id, Decimal("0.0000")) if comp_fy else None
            target_sec = section if section in ("REVENUE_OPERATIONS", "OTHER_INCOME") else "UNMAPPED"
            if target_sec == "REVENUE_OPERATIONS":
                total_direct_income += amount
            total_income += amount
            if comp_net_profit is not None and comp_amt is not None:
                comp_net_profit += comp_amt
            income_buckets[target_sec].append(
                StatementLineItemResponse(
                    ledger_id=m.ledger.id,
                    ledger_code=m.ledger.code,
                    ledger_name=m.ledger.name,
                    account_group_name=m.ledger.account_group.name,
                    section=target_sec,  # type: ignore[arg-type]
                    amount=str(amount),
                    comparative_amount=str(comp_amt) if comp_amt is not None else None,
                    variance=str(amount - comp_amt) if comp_amt is not None else None,
                )
            )
        else:
            amount = period_signed
            comp_amt = comp_map.get(m.ledger.id, Decimal("0.0000")) if comp_fy else None
            target_sec = (
                section
                if section in ("COST_OF_GOODS_OR_DIRECT_EXPENSE", "OPERATING_INDIRECT_EXPENSE")
                else "UNMAPPED"
            )
            if target_sec == "COST_OF_GOODS_OR_DIRECT_EXPENSE":
                total_direct_expense += amount
            total_expense += amount
            if comp_net_profit is not None and comp_amt is not None:
                comp_net_profit -= comp_amt
            expense_buckets[target_sec].append(
                StatementLineItemResponse(
                    ledger_id=m.ledger.id,
                    ledger_code=m.ledger.code,
                    ledger_name=m.ledger.name,
                    account_group_name=m.ledger.account_group.name,
                    section=target_sec,  # type: ignore[arg-type]
                    amount=str(amount),
                    comparative_amount=str(comp_amt) if comp_amt is not None else None,
                    variance=str(amount - comp_amt) if comp_amt is not None else None,
                )
            )

    def _build_sections(
        order: tuple[str, ...],
        buckets: dict[str, list[StatementLineItemResponse]],
    ) -> list[StatementSectionGroupResponse]:
        sections: list[StatementSectionGroupResponse] = []
        for sec in order:
            items = buckets.get(sec, [])
            if not items and sec == "UNMAPPED":
                continue
            tot = sum((Decimal(i.amount) for i in items), Decimal("0.0000"))
            comp_tot = (
                str(sum((Decimal(i.comparative_amount or "0") for i in items), Decimal("0.0000")))
                if comp_fy
                else None
            )
            sections.append(
                StatementSectionGroupResponse(
                    section=sec,  # type: ignore[arg-type]
                    label=SECTION_LABELS[sec],
                    total=str(tot),
                    comparative_total=comp_tot,
                    items=items,
                )
            )
        return sections

    gross_profit = total_direct_income - total_direct_expense
    net_profit = total_income - total_expense

    return ProfitAndLossResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        from_date=eff_from,
        to_date=eff_to,
        comparative_from_date=comp_fy.start_date if comp_fy else None,
        comparative_to_date=comp_fy.end_date if comp_fy else None,
        currency_code=company.base_currency,
        income_sections=_build_sections(("REVENUE_OPERATIONS", "OTHER_INCOME", "UNMAPPED"), income_buckets),
        expense_sections=_build_sections(
            ("COST_OF_GOODS_OR_DIRECT_EXPENSE", "OPERATING_INDIRECT_EXPENSE", "UNMAPPED"),
            expense_buckets,
        ),
        total_direct_income=str(total_direct_income),
        total_direct_expense=str(total_direct_expense),
        gross_profit=str(gross_profit),
        total_income=str(total_income),
        total_expense=str(total_expense),
        net_profit=str(net_profit),
        comparative_net_profit=str(comp_net_profit) if comp_net_profit is not None else None,
    )


def get_balance_sheet(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    as_of_date: date | None = None,
    comparative_fy_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
) -> BalanceSheetResponse:
    """Build Indian Schedule III compatible Balance Sheet reconciled to posted GL."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    _validate_branch_and_cost_centre_filters(
        db, ctx=ctx, company=company, branch_id=branch_id, cost_centre_id=None
    )
    eff_as_of = as_of_date or fy.end_date

    _, mappings = _resolve_mappings_index(
        db, organization_id=ctx.organization.id, company_id=company.id
    )
    movements = _compute_ledger_movements(
        db,
        ctx=ctx,
        company=company,
        fy=fy,
        from_date=fy.start_date,
        to_date=eff_as_of,
        branch_id=branch_id,
    )

    comp_fy: FinancialYear | None = None
    comp_closing: dict[uuid.UUID, Decimal] = {}
    comp_net_profit: Decimal | None = None
    if comparative_fy_id is not None:
        comp_fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=comparative_fy_id)
        comp_net_profit = Decimal("0.0000")
        for m in _compute_ledger_movements(
            db,
            ctx=ctx,
            company=company,
            fy=comp_fy,
            from_date=comp_fy.start_date,
            to_date=comp_fy.end_date,
            branch_id=branch_id,
        ):
            comp_closing[m.ledger.id] = m.closing_signed
            if m.ledger.account_group.classification in ("INCOME", "EXPENSE"):
                comp_net_profit += -m.closing_signed

    eq_lia_buckets: dict[str, list[StatementLineItemResponse]] = defaultdict(list)
    asset_buckets: dict[str, list[StatementLineItemResponse]] = defaultdict(list)

    current_period_net_profit = Decimal("0.0000")
    total_assets = Decimal("0.0000")
    total_eq_lia = Decimal("0.0000")
    comp_total_assets = Decimal("0.0000") if comp_fy else None
    comp_total_eq_lia = Decimal("0.0000") if comp_fy else None

    for m in movements:
        cls = m.ledger.account_group.classification
        if cls in ("INCOME", "EXPENSE"):
            current_period_net_profit += -m.closing_signed
            continue

        section, _, _ = mappings[m.ledger.id]
        comp_raw = comp_closing.get(m.ledger.id, Decimal("0.0000")) if comp_fy else None

        if cls == "ASSET":
            amt = m.closing_signed
            comp_amt = comp_raw if comp_raw is not None else None
            if amt == Decimal("0") and (comp_amt is None or comp_amt == Decimal("0")):
                continue
            target_sec = section if section in ("NON_CURRENT_ASSET", "CURRENT_ASSET") else "UNMAPPED"
            total_assets += amt
            if comp_total_assets is not None and comp_amt is not None:
                comp_total_assets += comp_amt
            asset_buckets[target_sec].append(
                StatementLineItemResponse(
                    ledger_id=m.ledger.id,
                    ledger_code=m.ledger.code,
                    ledger_name=m.ledger.name,
                    account_group_name=m.ledger.account_group.name,
                    section=target_sec,  # type: ignore[arg-type]
                    amount=str(amt),
                    comparative_amount=str(comp_amt) if comp_amt is not None else None,
                    variance=str(amt - comp_amt) if comp_amt is not None else None,
                )
            )
        else:
            amt = -m.closing_signed
            comp_amt = -comp_raw if comp_raw is not None else None
            if amt == Decimal("0") and (comp_amt is None or comp_amt == Decimal("0")):
                continue
            target_sec = (
                section
                if section
                in (
                    "EQUITY_SHARE_CAPITAL",
                    "EQUITY_RESERVES",
                    "NON_CURRENT_LIABILITY",
                    "CURRENT_LIABILITY",
                )
                else "UNMAPPED"
            )
            total_eq_lia += amt
            if comp_total_eq_lia is not None and comp_amt is not None:
                comp_total_eq_lia += comp_amt
            eq_lia_buckets[target_sec].append(
                StatementLineItemResponse(
                    ledger_id=m.ledger.id,
                    ledger_code=m.ledger.code,
                    ledger_name=m.ledger.name,
                    account_group_name=m.ledger.account_group.name,
                    section=target_sec,  # type: ignore[arg-type]
                    amount=str(amt),
                    comparative_amount=str(comp_amt) if comp_amt is not None else None,
                    variance=str(amt - comp_amt) if comp_amt is not None else None,
                )
            )

    # Add Current Period Profit / (Loss) to Equity Reserves & Surplus
    if current_period_net_profit != Decimal("0") or (
        comp_net_profit is not None and comp_net_profit != Decimal("0")
    ):
        eq_lia_buckets["EQUITY_RESERVES"].append(
            StatementLineItemResponse(
                ledger_id=None,
                ledger_code=None,
                ledger_name="Current Period Net Profit / (Loss)",
                account_group_name="Profit & Loss Appropriation",
                section="EQUITY_RESERVES",
                amount=str(current_period_net_profit),
                comparative_amount=str(comp_net_profit) if comp_net_profit is not None else None,
                variance=(
                    str(current_period_net_profit - comp_net_profit)
                    if comp_net_profit is not None
                    else None
                ),
            )
        )
        total_eq_lia += current_period_net_profit
        if comp_total_eq_lia is not None and comp_net_profit is not None:
            comp_total_eq_lia += comp_net_profit

    def _build_sections(
        order: tuple[str, ...],
        buckets: dict[str, list[StatementLineItemResponse]],
    ) -> list[StatementSectionGroupResponse]:
        res: list[StatementSectionGroupResponse] = []
        for sec in order:
            items = buckets.get(sec, [])
            if not items and sec == "UNMAPPED":
                continue
            tot = sum((Decimal(i.amount) for i in items), Decimal("0.0000"))
            comp_tot = (
                str(sum((Decimal(i.comparative_amount or "0") for i in items), Decimal("0.0000")))
                if comp_fy
                else None
            )
            res.append(
                StatementSectionGroupResponse(
                    section=sec,  # type: ignore[arg-type]
                    label=SECTION_LABELS[sec],
                    total=str(tot),
                    comparative_total=comp_tot,
                    items=items,
                )
            )
        return res

    diff = abs(total_assets - total_eq_lia)
    return BalanceSheetResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        as_of_date=eff_as_of,
        comparative_as_of_date=comp_fy.end_date if comp_fy else None,
        currency_code=company.base_currency,
        equity_and_liabilities=_build_sections(
            (
                "EQUITY_SHARE_CAPITAL",
                "EQUITY_RESERVES",
                "NON_CURRENT_LIABILITY",
                "CURRENT_LIABILITY",
                "UNMAPPED",
            ),
            eq_lia_buckets,
        ),
        assets=_build_sections(("NON_CURRENT_ASSET", "CURRENT_ASSET", "UNMAPPED"), asset_buckets),
        current_period_net_profit=str(current_period_net_profit),
        comparative_net_profit=str(comp_net_profit) if comp_net_profit is not None else None,
        total_equity_and_liabilities=str(total_eq_lia),
        total_assets=str(total_assets),
        comparative_total_equity_and_liabilities=(
            str(comp_total_eq_lia) if comp_total_eq_lia is not None else None
        ),
        comparative_total_assets=str(comp_total_assets) if comp_total_assets is not None else None,
        difference=str(diff),
        is_reconciled=(diff == Decimal("0.0000")),
    )


def get_day_book(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    voucher_type: str | None = None,
    branch_id: uuid.UUID | None = None,
    sort_by: str = "posting_date",
    sort_order: str = "desc",
) -> list[DayBookRowResponse]:
    """Chronological Day Book / Journal Register of posted vouchers."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    _validate_branch_and_cost_centre_filters(
        db, ctx=ctx, company=company, branch_id=branch_id, cost_centre_id=None
    )
    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    filters = [
        Voucher.organization_id == ctx.organization.id,
        Voucher.company_id == company.id,
        Voucher.financial_year_id == fy.id,
        Voucher.status.in_(("POSTED", "REVERSED")),
        Voucher.posting_date >= eff_from,
        Voucher.posting_date <= eff_to,
    ]
    if voucher_type:
        filters.append(Voucher.voucher_type == voucher_type.upper())
    if branch_id is not None:
        filters.append(Voucher.branch_id == branch_id)

    branches = {
        b.id: b.name
        for b in db.scalars(select(Branch).where(Branch.company_id == company.id)).all()
    }
    sort_col_map = {
        "posting_date": Voucher.posting_date,
        "voucher_number": Voucher.voucher_number,
        "voucher_type": Voucher.voucher_type,
        "total_debit": Voucher.total_debit,
    }
    sort_col = sort_col_map.get(sort_by, Voucher.posting_date)
    order_expr = asc(sort_col) if sort_order.lower() == "asc" else desc(sort_col)

    rows = list(
        db.scalars(
            select(Voucher)
            .where(*filters)
            .order_by(order_expr, asc(Voucher.voucher_number))
        ).all()
    )
    return [
        DayBookRowResponse(
            voucher_id=v.id,
            voucher_number=v.voucher_number,
            voucher_type=v.voucher_type,
            status=v.status,
            posting_date=v.posting_date,
            reference_number=v.reference_number,
            narration=v.narration,
            branch_name=branches.get(v.branch_id) if v.branch_id else None,
            total_debit=str(v.total_debit),
            total_credit=str(v.total_credit),
            currency_code=v.currency_code,
        )
        for v in rows
    ]


def get_ledger_statement(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    ledger_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
    cost_centre_id: uuid.UUID | None = None,
) -> LedgerStatementResponse:
    """General Ledger / Cash Book / Bank Book statement with running Dr/Cr balance."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    _validate_branch_and_cost_centre_filters(
        db, ctx=ctx, company=company, branch_id=branch_id, cost_centre_id=cost_centre_id
    )
    ledger = db.scalar(
        select(Ledger).where(
            Ledger.id == ledger_id,
            Ledger.organization_id == ctx.organization.id,
            Ledger.company_id == company.id,
        )
    )
    if ledger is None:
        raise AppError(
            code="LEDGER_NOT_FOUND",
            message="Ledger not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    opening_signed = Decimal("0.0000")
    if branch_id is None and cost_centre_id is None:
        ob = db.scalar(
            select(LedgerOpeningBalance).where(
                LedgerOpeningBalance.financial_year_id == fy.id,
                LedgerOpeningBalance.ledger_id == ledger.id,
            )
        )
        if ob is not None:
            amt = Decimal(ob.amount).quantize(Decimal("0.0001"))
            opening_signed = amt if ob.direction == "DEBIT" else -amt

    je_filters = [
        JournalEntry.organization_id == ctx.organization.id,
        JournalEntry.company_id == company.id,
        JournalEntry.financial_year_id == fy.id,
        JournalEntry.ledger_id == ledger.id,
    ]
    if branch_id is not None:
        je_filters.append(JournalEntry.branch_id == branch_id)
    if cost_centre_id is not None:
        je_filters.append(JournalEntry.cost_centre_id == cost_centre_id)

    if eff_from > fy.start_date:
        pre_row = db.execute(
            select(
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            ).where(
                *je_filters,
                JournalEntry.entry_date >= fy.start_date,
                JournalEntry.entry_date < eff_from,
            )
        ).one()
        opening_signed += _q4(Decimal(str(pre_row[0]))) - _q4(Decimal(str(pre_row[1])))

    entries = list(
        db.scalars(
            select(JournalEntry)
            .where(
                *je_filters,
                JournalEntry.entry_date >= eff_from,
                JournalEntry.entry_date <= eff_to,
            )
            .order_by(asc(JournalEntry.entry_date), asc(JournalEntry.created_at))
        ).all()
    )

    voucher_ids = {e.voucher_id for e in entries}
    vouchers_by_id = (
        {
            v.id: v
            for v in db.scalars(
                select(Voucher).options(joinedload(Voucher.lines)).where(Voucher.id.in_(voucher_ids))
            )
            .unique()
            .all()
        }
        if voucher_ids
        else {}
    )
    all_ledgers = {
        l.id: l
        for l in db.scalars(select(Ledger).where(Ledger.company_id == company.id)).all()
    }

    running = opening_signed
    total_dr = Decimal("0.0000")
    total_cr = Decimal("0.0000")
    rows: list[LedgerBookEntryResponse] = []

    for je in entries:
        dr = Decimal(je.base_debit_amount).quantize(Decimal("0.0001"))
        cr = Decimal(je.base_credit_amount).quantize(Decimal("0.0001"))
        total_dr += dr
        total_cr += cr
        running = running + dr - cr

        voucher = vouchers_by_id.get(je.voucher_id)
        counterparts = []
        if voucher is not None:
            for vl in voucher.lines:
                if vl.ledger_id != ledger.id:
                    other = all_ledgers.get(vl.ledger_id)
                    if other is not None:
                        counterparts.append(other.name)
        particulars = ", ".join(dict.fromkeys(counterparts)) or ledger.name

        rows.append(
            LedgerBookEntryResponse(
                journal_entry_id=je.id,
                voucher_id=je.voucher_id,
                voucher_number=je.voucher_number,
                voucher_type=je.voucher_type,
                entry_date=je.entry_date,
                narration=voucher.narration if voucher else None,
                particulars=particulars,
                debit_amount=str(dr),
                credit_amount=str(cr),
                running_balance=str(abs(running)),
                running_direction="DEBIT" if running >= Decimal("0") else "CREDIT",
            )
        )

    return LedgerStatementResponse(
        ledger_id=ledger.id,
        ledger_code=ledger.code,
        ledger_name=ledger.name,
        currency_code=company.base_currency,
        from_date=eff_from,
        to_date=eff_to,
        opening_balance=str(abs(opening_signed)),
        opening_direction="DEBIT" if opening_signed >= Decimal("0") else "CREDIT",
        entries=rows,
        total_debit=str(total_dr),
        total_credit=str(total_cr),
        closing_balance=str(abs(running)),
        closing_direction="DEBIT" if running >= Decimal("0") else "CREDIT",
    )


def get_group_summary(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    account_group_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
) -> GroupSummaryResponse:
    """Summarize opening, period, and closing balances rolled up by Account Group."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    _validate_branch_and_cost_centre_filters(
        db, ctx=ctx, company=company, branch_id=branch_id, cost_centre_id=None
    )
    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    groups = list(
        db.scalars(
            select(AccountGroup)
            .where(
                AccountGroup.organization_id == ctx.organization.id,
                AccountGroup.company_id == company.id,
            )
            .order_by(asc(AccountGroup.sort_order), asc(AccountGroup.name))
        ).all()
    )
    children_by_parent: dict[uuid.UUID | None, list[AccountGroup]] = defaultdict(list)
    for g in groups:
        children_by_parent[g.parent_id].append(g)

    def _descendants(root_id: uuid.UUID) -> set[uuid.UUID]:
        ids = {root_id}
        stack = [root_id]
        while stack:
            curr = stack.pop()
            for ch in children_by_parent.get(curr, []):
                if ch.id not in ids:
                    ids.add(ch.id)
                    stack.append(ch.id)
        return ids

    movements = _compute_ledger_movements(
        db,
        ctx=ctx,
        company=company,
        fy=fy,
        from_date=eff_from,
        to_date=eff_to,
        branch_id=branch_id,
    )

    target_groups = (
        children_by_parent.get(account_group_id, [])
        if account_group_id is not None
        else [g for g in groups if g.parent_id is None]
    )
    if account_group_id is not None and not target_groups:
        target_groups = [g for g in groups if g.id == account_group_id]

    rows: list[GroupSummaryRowResponse] = []
    tot_close_dr = Decimal("0.0000")
    tot_close_cr = Decimal("0.0000")

    for grp in target_groups:
        desc_ids = _descendants(grp.id)
        grp_moves = [m for m in movements if m.ledger.account_group_id in desc_ids]
        open_signed = sum((m.opening_signed for m in grp_moves), Decimal("0.0000"))
        per_dr = sum((m.period_debit for m in grp_moves), Decimal("0.0000"))
        per_cr = sum((m.period_credit for m in grp_moves), Decimal("0.0000"))
        close_signed = sum((m.closing_signed for m in grp_moves), Decimal("0.0000"))

        open_dr = open_signed if open_signed > Decimal("0") else Decimal("0.0000")
        open_cr = abs(open_signed) if open_signed < Decimal("0") else Decimal("0.0000")
        close_dr = close_signed if close_signed > Decimal("0") else Decimal("0.0000")
        close_cr = abs(close_signed) if close_signed < Decimal("0") else Decimal("0.0000")
        tot_close_dr += close_dr
        tot_close_cr += close_cr

        rows.append(
            GroupSummaryRowResponse(
                account_group_id=grp.id,
                code=grp.code,
                name=grp.name,
                classification=grp.classification,
                opening_debit=str(open_dr),
                opening_credit=str(open_cr),
                period_debit=str(per_dr),
                period_credit=str(per_cr),
                closing_debit=str(close_dr),
                closing_credit=str(close_cr),
            )
        )

    return GroupSummaryResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        from_date=eff_from,
        to_date=eff_to,
        currency_code=company.base_currency,
        rows=rows,
        total_closing_debit=str(tot_close_dr),
        total_closing_credit=str(tot_close_cr),
    )


def get_ageing_report(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    party_type: str,
    financial_year_id: uuid.UUID | None = None,
    as_of_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> AgeingReportResponse:
    """FIFO Receivables & Payables Ageing Analysis reconciled to party ledger closing balances."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    _validate_branch_and_cost_centre_filters(
        db, ctx=ctx, company=company, branch_id=branch_id, cost_centre_id=None
    )
    eff_as_of = as_of_date or fy.end_date
    target_ledger_type = "DEBTOR" if party_type == "RECEIVABLE" else "CREDITOR"

    party_ledgers = list(
        db.scalars(
            select(Ledger)
            .where(
                Ledger.organization_id == ctx.organization.id,
                Ledger.company_id == company.id,
                Ledger.ledger_type == target_ledger_type,
            )
            .order_by(asc(Ledger.code))
        ).all()
    )
    if not party_ledgers:
        return AgeingReportResponse(
            company_id=company.id,
            as_of_date=eff_as_of,
            party_type=party_type,  # type: ignore[arg-type]
            currency_code=company.base_currency,
            rows=[],
            total_outstanding="0.0000",
            total_0_30="0.0000",
            total_31_60="0.0000",
            total_61_90="0.0000",
            total_91_180="0.0000",
            total_over_180="0.0000",
        )

    ledger_ids = [l.id for l in party_ledgers]
    obs_by_ledger: dict[uuid.UUID, LedgerOpeningBalance] = {}
    if branch_id is None:
        obs_by_ledger = {
            ob.ledger_id: ob
            for ob in db.scalars(
                select(LedgerOpeningBalance).where(
                    LedgerOpeningBalance.financial_year_id == fy.id,
                    LedgerOpeningBalance.ledger_id.in_(ledger_ids),
                )
            ).all()
        }

    je_filters = [
        JournalEntry.organization_id == ctx.organization.id,
        JournalEntry.company_id == company.id,
        JournalEntry.financial_year_id == fy.id,
        JournalEntry.ledger_id.in_(ledger_ids),
        JournalEntry.entry_date <= eff_as_of,
    ]
    if branch_id is not None:
        je_filters.append(JournalEntry.branch_id == branch_id)

    entries_by_ledger: dict[uuid.UUID, list[JournalEntry]] = defaultdict(list)
    for je in db.scalars(
        select(JournalEntry).where(*je_filters).order_by(asc(JournalEntry.entry_date), asc(JournalEntry.created_at))
    ).all():
        entries_by_ledger[je.ledger_id].append(je)

    rows: list[AgeingRowResponse] = []
    tot_out = Decimal("0.0000")
    t_0_30 = Decimal("0.0000")
    t_31_60 = Decimal("0.0000")
    t_61_90 = Decimal("0.0000")
    t_91_180 = Decimal("0.0000")
    t_over_180 = Decimal("0.0000")

    for ledger in party_ledgers:
        # Represent receivable invoices as +items and receipts as reductions (opposite for payable)
        charges: list[tuple[date, Decimal]] = []
        settlements = Decimal("0.0000")

        ob = obs_by_ledger.get(ledger.id)
        if ob is not None and ob.amount > Decimal("0"):
            amt = Decimal(ob.amount).quantize(Decimal("0.0001"))
            if (party_type == "RECEIVABLE" and ob.direction == "DEBIT") or (
                party_type == "PAYABLE" and ob.direction == "CREDIT"
            ):
                charges.append((ob.effective_date, amt))
            else:
                settlements += amt

        for je in entries_by_ledger.get(ledger.id, []):
            dr = Decimal(je.base_debit_amount).quantize(Decimal("0.0001"))
            cr = Decimal(je.base_credit_amount).quantize(Decimal("0.0001"))
            if party_type == "RECEIVABLE":
                if dr > Decimal("0"):
                    charges.append((je.entry_date, dr))
                if cr > Decimal("0"):
                    settlements += cr
            else:
                if cr > Decimal("0"):
                    charges.append((je.entry_date, cr))
                if dr > Decimal("0"):
                    settlements += dr

        # FIFO settle oldest charges first
        open_items: list[tuple[date, Decimal]] = []
        rem_settlement = settlements
        for dt, amt in charges:
            if rem_settlement >= amt:
                rem_settlement -= amt
            elif rem_settlement > Decimal("0"):
                open_items.append((dt, amt - rem_settlement))
                rem_settlement = Decimal("0.0000")
            else:
                open_items.append((dt, amt))

        outstanding = sum((amt for _, amt in open_items), Decimal("0.0000"))
        if outstanding == Decimal("0") and rem_settlement == Decimal("0"):
            continue

        b0 = Decimal("0.0000")
        b1 = Decimal("0.0000")
        b2 = Decimal("0.0000")
        b3 = Decimal("0.0000")
        b4 = Decimal("0.0000")

        for dt, amt in open_items:
            age_days = max(0, (eff_as_of - dt).days)
            if age_days <= 30:
                b0 += amt
            elif age_days <= 60:
                b1 += amt
            elif age_days <= 90:
                b2 += amt
            elif age_days <= 180:
                b3 += amt
            else:
                b4 += amt

        if outstanding > Decimal("0"):
            direction = "DEBIT" if party_type == "RECEIVABLE" else "CREDIT"
            display_out = outstanding
        else:
            # Unapplied advance
            direction = "CREDIT" if party_type == "RECEIVABLE" else "DEBIT"
            display_out = rem_settlement

        tot_out += display_out
        t_0_30 += b0
        t_31_60 += b1
        t_61_90 += b2
        t_91_180 += b3
        t_over_180 += b4

        rows.append(
            AgeingRowResponse(
                ledger_id=ledger.id,
                ledger_code=ledger.code,
                ledger_name=ledger.name,
                party_type=party_type,  # type: ignore[arg-type]
                outstanding_amount=str(display_out),
                balance_direction=direction,  # type: ignore[arg-type]
                bucket_0_30=str(b0),
                bucket_31_60=str(b1),
                bucket_61_90=str(b2),
                bucket_91_180=str(b3),
                bucket_over_180=str(b4),
            )
        )

    return AgeingReportResponse(
        company_id=company.id,
        as_of_date=eff_as_of,
        party_type=party_type,  # type: ignore[arg-type]
        currency_code=company.base_currency,
        rows=rows,
        total_outstanding=str(tot_out),
        total_0_30=str(t_0_30),
        total_31_60=str(t_31_60),
        total_61_90=str(t_61_90),
        total_91_180=str(t_91_180),
        total_over_180=str(t_over_180),
    )


def get_cash_flow_statement(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    method: CashFlowMethod = "INDIRECT",
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> CashFlowResponse:
    """Compute Direct or Indirect Cash Flow Statement reconciled to Cash & Cash Equivalents."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    _validate_branch_and_cost_centre_filters(
        db, ctx=ctx, company=company, branch_id=branch_id, cost_centre_id=None
    )
    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    _, mappings = _resolve_mappings_index(
        db, organization_id=ctx.organization.id, company_id=company.id
    )
    movements = _compute_ledger_movements(
        db,
        ctx=ctx,
        company=company,
        fy=fy,
        from_date=eff_from,
        to_date=eff_to,
        branch_id=branch_id,
    )

    cash_eq_ids = {
        m.ledger.id
        for m in movements
        if mappings[m.ledger.id][1] == "CASH_EQUIVALENT"
    }
    opening_cash = sum(
        (m.opening_signed for m in movements if m.ledger.id in cash_eq_ids),
        Decimal("0.0000"),
    )
    closing_cash = sum(
        (m.closing_signed for m in movements if m.ledger.id in cash_eq_ids),
        Decimal("0.0000"),
    )

    op_items: list[CashFlowLineItemResponse] = []
    inv_items: list[CashFlowLineItemResponse] = []
    fin_items: list[CashFlowLineItemResponse] = []

    if method == "INDIRECT":
        net_profit = sum(
            (
                -(m.period_debit - m.period_credit)
                for m in movements
                if m.ledger.account_group.classification in ("INCOME", "EXPENSE")
            ),
            Decimal("0.0000"),
        )
        op_items.append(
            CashFlowLineItemResponse(
                label="Net Profit / (Loss) before Tax & Adjustments",
                amount=str(net_profit),
                ledger_id=None,
            )
        )
        for m in movements:
            if m.ledger.id in cash_eq_ids:
                continue
            if m.ledger.account_group.classification in ("INCOME", "EXPENSE"):
                continue
            _, activity, _ = mappings[m.ledger.id]
            cash_delta = -(m.closing_signed - m.opening_signed)
            if cash_delta == Decimal("0"):
                continue
            item = CashFlowLineItemResponse(
                label=f"{m.ledger.code} — {m.ledger.name}",
                amount=str(cash_delta),
                ledger_id=m.ledger.id,
            )
            if activity == "INVESTING":
                inv_items.append(item)
            elif activity == "FINANCING":
                fin_items.append(item)
            else:
                op_items.append(item)
    else:
        # Direct method: classify actual cash & cash-equivalent voucher counterparts
        v_filters = [
            Voucher.organization_id == ctx.organization.id,
            Voucher.company_id == company.id,
            Voucher.financial_year_id == fy.id,
            Voucher.status.in_(("POSTED", "REVERSED")),
            Voucher.posting_date >= eff_from,
            Voucher.posting_date <= eff_to,
        ]
        if branch_id is not None:
            v_filters.append(Voucher.branch_id == branch_id)

        vouchers = list(
            db.scalars(
                select(Voucher)
                .options(joinedload(Voucher.journal_entries))
                .where(*v_filters)
            )
            .unique()
            .all()
        )
        ledgers_by_id = {m.ledger.id: m.ledger for m in movements}
        direct_totals: dict[tuple[str, uuid.UUID], Decimal] = defaultdict(lambda: Decimal("0.0000"))

        for v in vouchers:
            cash_jes = [je for je in v.journal_entries if je.ledger_id in cash_eq_ids]
            if not cash_jes:
                continue
            other_jes = [je for je in v.journal_entries if je.ledger_id not in cash_eq_ids]
            if not other_jes:
                # Internal transfer between cash & bank (Contra) -> net cash impact is 0
                continue

            cash_net = sum(
                (Decimal(je.base_debit_amount) - Decimal(je.base_credit_amount) for je in cash_jes),
                Decimal("0.0000"),
            )
            other_net_sum = sum(
                (-(Decimal(je.base_debit_amount) - Decimal(je.base_credit_amount)) for je in other_jes),
                Decimal("0.0000"),
            )
            if cash_net == Decimal("0") or other_net_sum == Decimal("0"):
                continue

            # Scale proportionally when a voucher mixes cash and non-cash settlement lines
            ratio = cash_net / other_net_sum
            allocated_sum = Decimal("0.0000")
            for idx, je in enumerate(other_jes):
                _, activity, _ = mappings[je.ledger_id]
                raw_contrib = -(Decimal(je.base_debit_amount) - Decimal(je.base_credit_amount))
                if idx == len(other_jes) - 1:
                    contrib = cash_net - allocated_sum
                else:
                    contrib = _q4(raw_contrib * ratio)
                    allocated_sum += contrib
                bucket = activity if activity in ("INVESTING", "FINANCING") else "OPERATING"
                direct_totals[(bucket, je.ledger_id)] += contrib

        for (bucket, lid), amt in sorted(direct_totals.items(), key=lambda x: ledgers_by_id[x[0][1]].code):
            if amt == Decimal("0"):
                continue
            led = ledgers_by_id[lid]
            item = CashFlowLineItemResponse(
                label=f"{led.code} — {led.name}",
                amount=str(amt),
                ledger_id=lid,
            )
            if bucket == "INVESTING":
                inv_items.append(item)
            elif bucket == "FINANCING":
                fin_items.append(item)
            else:
                op_items.append(item)

    net_op = sum((Decimal(i.amount) for i in op_items), Decimal("0.0000"))
    net_inv = sum((Decimal(i.amount) for i in inv_items), Decimal("0.0000"))
    net_fin = sum((Decimal(i.amount) for i in fin_items), Decimal("0.0000"))
    net_change = net_op + net_inv + net_fin
    computed_closing = opening_cash + net_change

    return CashFlowResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        from_date=eff_from,
        to_date=eff_to,
        method=method,
        currency_code=company.base_currency,
        operating_items=op_items,
        investing_items=inv_items,
        financing_items=fin_items,
        net_operating=str(net_op),
        net_investing=str(net_inv),
        net_financing=str(net_fin),
        net_change_in_cash=str(net_change),
        opening_cash_and_equivalents=str(opening_cash),
        closing_cash_and_equivalents=str(closing_cash),
        computed_closing_cash=str(computed_closing),
        is_reconciled=(computed_closing == closing_cash),
    )


def get_fund_flow_statement(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> FundFlowResponse:
    """Fund Flow Statement reconciled to Schedule of Changes in Working Capital."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    _validate_branch_and_cost_centre_filters(
        db, ctx=ctx, company=company, branch_id=branch_id, cost_centre_id=None
    )
    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    _, mappings = _resolve_mappings_index(
        db, organization_id=ctx.organization.id, company_id=company.id
    )
    movements = _compute_ledger_movements(
        db,
        ctx=ctx,
        company=company,
        fy=fy,
        from_date=eff_from,
        to_date=eff_to,
        branch_id=branch_id,
    )

    funds_from_operations = Decimal("0.0000")
    sources: list[CashFlowLineItemResponse] = []
    applications: list[CashFlowLineItemResponse] = []
    wc_items: list[WorkingCapitalItemResponse] = []
    net_wc_change = Decimal("0.0000")

    for m in movements:
        cls = m.ledger.account_group.classification
        section, _, _ = mappings[m.ledger.id]
        if cls in ("INCOME", "EXPENSE"):
            funds_from_operations += -(m.period_debit - m.period_credit)
            continue

        if section in ("CURRENT_ASSET", "CURRENT_LIABILITY"):
            # Working capital change = increase in CA or decrease in CL => +(closing_signed - opening_signed)
            wc_delta = m.closing_signed - m.opening_signed
            if m.opening_signed == Decimal("0") and m.closing_signed == Decimal("0"):
                continue
            net_wc_change += wc_delta
            if section == "CURRENT_ASSET":
                open_disp = m.opening_signed
                close_disp = m.closing_signed
            else:
                open_disp = -m.opening_signed
                close_disp = -m.closing_signed
            wc_items.append(
                WorkingCapitalItemResponse(
                    ledger_id=m.ledger.id,
                    ledger_code=m.ledger.code,
                    ledger_name=m.ledger.name,
                    category=section,  # type: ignore[arg-type]
                    opening_balance=str(open_disp),
                    closing_balance=str(close_disp),
                    working_capital_change=str(wc_delta),
                )
            )
        else:
            # Non-current / Equity funds flow: source if -(closing - opening) > 0, application if < 0
            fund_delta = -(m.closing_signed - m.opening_signed)
            if fund_delta > Decimal("0"):
                sources.append(
                    CashFlowLineItemResponse(
                        label=f"{m.ledger.code} — {m.ledger.name}",
                        amount=str(fund_delta),
                        ledger_id=m.ledger.id,
                    )
                )
            elif fund_delta < Decimal("0"):
                applications.append(
                    CashFlowLineItemResponse(
                        label=f"{m.ledger.code} — {m.ledger.name}",
                        amount=str(abs(fund_delta)),
                        ledger_id=m.ledger.id,
                    )
                )

    if funds_from_operations > Decimal("0"):
        sources.insert(
            0,
            CashFlowLineItemResponse(
                label="Funds from Operations",
                amount=str(funds_from_operations),
                ledger_id=None,
            ),
        )
    elif funds_from_operations < Decimal("0"):
        applications.insert(
            0,
            CashFlowLineItemResponse(
                label="Funds Lost in Operations",
                amount=str(abs(funds_from_operations)),
                ledger_id=None,
            ),
        )

    tot_sources = sum((Decimal(i.amount) for i in sources), Decimal("0.0000"))
    tot_apps = sum((Decimal(i.amount) for i in applications), Decimal("0.0000"))
    net_fund_flow = tot_sources - tot_apps

    return FundFlowResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        from_date=eff_from,
        to_date=eff_to,
        currency_code=company.base_currency,
        funds_from_operations=str(funds_from_operations),
        sources_of_funds=sources,
        applications_of_funds=applications,
        total_sources=str(tot_sources),
        total_applications=str(tot_apps),
        net_fund_flow=str(net_fund_flow),
        working_capital_items=wc_items,
        net_working_capital_change=str(net_wc_change),
        is_reconciled=(net_fund_flow == net_wc_change),
    )


def get_cost_centre_report(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
) -> CostCentreReportResponse:
    """Aggregate posted General Ledger movements per Cost Centre."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    _validate_branch_and_cost_centre_filters(
        db, ctx=ctx, company=company, branch_id=branch_id, cost_centre_id=None
    )
    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    centres = {
        cc.id: cc
        for cc in db.scalars(
            select(CostCentre)
            .options(joinedload(CostCentre.category))
            .where(
                CostCentre.organization_id == ctx.organization.id,
                CostCentre.company_id == company.id,
            )
        ).all()
    }

    filters = [
        JournalEntry.organization_id == ctx.organization.id,
        JournalEntry.company_id == company.id,
        JournalEntry.financial_year_id == fy.id,
        JournalEntry.cost_centre_id.is_not(None),
        JournalEntry.entry_date >= eff_from,
        JournalEntry.entry_date <= eff_to,
    ]
    if branch_id is not None:
        filters.append(JournalEntry.branch_id == branch_id)

    agg = db.execute(
        select(
            JournalEntry.cost_centre_id,
            func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
            func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            func.count(JournalEntry.id),
        )
        .where(*filters)
        .group_by(JournalEntry.cost_centre_id)
    ).all()

    rows: list[CostCentreReportRowResponse] = []
    tot_dr = Decimal("0.0000")
    tot_cr = Decimal("0.0000")

    for cc_id, raw_dr, raw_cr, cnt in agg:
        if cc_id is None:
            continue
        cc = centres.get(cc_id)
        if cc is None:
            continue
        dr = _q4(Decimal(str(raw_dr)))
        cr = _q4(Decimal(str(raw_cr)))
        net = dr - cr
        tot_dr += dr
        tot_cr += cr
        rows.append(
            CostCentreReportRowResponse(
                cost_centre_id=cc.id,
                cost_centre_code=cc.code,
                cost_centre_name=cc.name,
                category_name=cc.category.name,
                total_debit=str(dr),
                total_credit=str(cr),
                net_amount=str(abs(net)),
                net_direction="DEBIT" if net >= Decimal("0") else "CREDIT",
                entry_count=int(cnt),
            )
        )

    rows.sort(key=lambda r: r.cost_centre_code)
    return CostCentreReportResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        from_date=eff_from,
        to_date=eff_to,
        currency_code=company.base_currency,
        rows=rows,
        total_debit=str(tot_dr),
        total_credit=str(tot_cr),
    )
