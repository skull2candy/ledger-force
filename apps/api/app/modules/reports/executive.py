"""Executive Financial Intelligence & Suspense Workbench aggregations derived from posted GL and subledgers."""

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.context import TenantContext
from app.modules.banking.models import BankStatementLine
from app.modules.companies.models import Company, FinancialYear
from app.modules.costing.models import CostBudget
from app.modules.gst.models import GstInvoice, GstReconciliationRecord
from app.modules.ledger.models import JournalEntry, Voucher
from app.modules.masters.models import CostCentre, Ledger
from app.modules.reports.schemas import (
    AgeingRowResponse,
    ExecutiveAgeingBucketResponse,
    ExecutiveBreakdownItemResponse,
    ExecutiveKpiMetricResponse,
    ExecutiveMonthlyPointResponse,
    ExecutiveOperationalSummaryResponse,
    ExecutiveRatiosResponse,
    ExecutiveRecentVoucherResponse,
    ExecutiveSummaryResponse,
    ExecutiveWarningResponse,
    SuspenseItemResponse,
    SuspenseWorkbenchResponse,
)
from app.modules.reports.service import (
    _compute_ledger_movements,
    _resolve_fy,
    _resolve_mappings_index,
    get_ageing_report,
    get_profit_and_loss,
)

MONTH_NAMES = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"))


def _pct_change(current: Decimal, previous: Decimal | None) -> str | None:
    if previous is None or previous == Decimal("0"):
        return None
    diff = ((current - previous) / abs(previous)) * Decimal("100")
    return str(_q2(diff))


def _month_keys_between(start_dt: date, end_dt: date) -> list[str]:
    keys: list[str] = []
    year, month = start_dt.year, start_dt.month
    while (year, month) <= (end_dt.year, end_dt.month):
        keys.append(f"{year:04d}-{month:02d}")
        month += 1
        if month > 12:
            month = 1
            year += 1
    return keys


def _month_label(ym: str) -> str:
    yr, mo = ym.split("-")
    return f"{MONTH_NAMES[int(mo) - 1]} {yr[2:]}"


def build_executive_summary(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    as_of_date: date | None = None,
) -> ExecutiveSummaryResponse:
    """Compute real CFO, Accountant, and Board metrics strictly from persisted database records."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    eff_as_of = as_of_date or fy.end_date
    if eff_as_of > fy.end_date:
        eff_as_of = fy.end_date
    if eff_as_of < fy.start_date:
        eff_as_of = fy.start_date

    prior_fy = db.scalar(
        select(FinancialYear)
        .where(
            FinancialYear.organization_id == ctx.organization.id,
            FinancialYear.company_id == company.id,
            FinancialYear.end_date < fy.start_date,
        )
        .order_by(FinancialYear.end_date.desc())
        .limit(1)
    )
    comp_fy_id = prior_fy.id if prior_fy else None

    pnl = get_profit_and_loss(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=fy.id,
        from_date=fy.start_date,
        to_date=eff_as_of,
        comparative_fy_id=comp_fy_id,
    )
    ar_ageing = get_ageing_report(
        db,
        ctx=ctx,
        company=company,
        party_type="RECEIVABLE",
        as_of_date=eff_as_of,
    )
    ap_ageing = get_ageing_report(
        db,
        ctx=ctx,
        company=company,
        party_type="PAYABLE",
        as_of_date=eff_as_of,
    )

    movements = _compute_ledger_movements(
        db,
        ctx=ctx,
        company=company,
        fy=fy,
        from_date=fy.start_date,
        to_date=eff_as_of,
    )
    _, mappings = _resolve_mappings_index(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
    )

    prior_movements = (
        _compute_ledger_movements(
            db,
            ctx=ctx,
            company=company,
            fy=prior_fy,
            from_date=prior_fy.start_date,
            to_date=prior_fy.end_date,
        )
        if prior_fy
        else []
    )

    total_revenue = Decimal(pnl.total_income)
    total_expenses = Decimal(pnl.total_expense)
    gross_profit = Decimal(pnl.gross_profit)
    net_profit = Decimal(pnl.net_profit)
    net_margin_pct = (
        _q2((net_profit / total_revenue) * Decimal("100"))
        if total_revenue != Decimal("0")
        else None
    )
    gross_margin_pct = (
        _q2((gross_profit / total_revenue) * Decimal("100"))
        if total_revenue != Decimal("0")
        else None
    )

    # Opening and closing ledger metrics
    cash_open = Decimal("0.0000")
    cash_close = Decimal("0.0000")
    wc_open = Decimal("0.0000")
    current_assets = Decimal("0.0000")
    current_liabilities = Decimal("0.0000")
    non_current_liabilities = Decimal("0.0000")
    total_equity = Decimal(pnl.net_profit)
    total_assets = Decimal("0.0000")
    inventory_balance = Decimal("0.0000")
    gst_output = Decimal("0.0000")
    gst_input = Decimal("0.0000")
    suspense_debit = Decimal("0.0000")
    suspense_credit = Decimal("0.0000")

    rev_items: list[tuple[Ledger, Decimal]] = []
    exp_items: list[tuple[Ledger, Decimal]] = []
    ledger_lookup: dict[uuid.UUID, Ledger] = {}

    for m in movements:
        led = m.ledger
        ledger_lookup[led.id] = led
        cls = led.account_group.classification
        grp_code = led.account_group.code
        section, _, is_wc = mappings[led.id]
        open_signed = m.opening_signed
        close_signed = m.closing_signed
        period_signed = m.period_debit - m.period_credit

        if led.ledger_type in ("CASH", "BANK") or grp_code in ("CASH", "BANK"):
            cash_open += open_signed
            cash_close += close_signed

        if section == "CURRENT_ASSET" or is_wc and cls == "ASSET":
            wc_open += open_signed
            current_assets += close_signed
        elif section == "CURRENT_LIABILITY" or is_wc and cls == "LIABILITY":
            wc_open += open_signed  # negative credit reduces working capital
            current_liabilities += -close_signed

        if cls == "ASSET":
            total_assets += close_signed
            if "INVENTORY" in led.name.upper() or "STOCK" in led.name.upper():
                inventory_balance += close_signed
        elif cls == "LIABILITY":
            if section == "NON_CURRENT_LIABILITY":
                non_current_liabilities += -close_signed
        elif cls == "EQUITY":
            total_equity += -close_signed

        if led.ledger_type == "TAX" or grp_code in ("TAX_LIA", "ITC"):
            if cls == "LIABILITY" or grp_code == "TAX_LIA":
                gst_output += -close_signed
            elif cls == "ASSET" or grp_code == "ITC":
                gst_input += close_signed

        if "SUSPENSE" in led.name.upper() or "SUSPENSE" in led.code.upper():
            if close_signed >= Decimal("0"):
                suspense_debit += close_signed
            else:
                suspense_credit += -close_signed

        if cls == "INCOME" and -period_signed != Decimal("0"):
            rev_items.append((led, -period_signed))
        elif cls == "EXPENSE" and period_signed != Decimal("0"):
            exp_items.append((led, period_signed))

    ar_balance = Decimal(ar_ageing.total_outstanding)
    ap_balance = Decimal(ap_ageing.total_outstanding)
    working_capital = current_assets - current_liabilities
    gst_liability = gst_output - gst_input
    suspense_balance = suspense_debit - suspense_credit

    # Prior FY comparative KPI values
    prior_rev = None
    prior_exp = None
    prior_gp = None
    prior_np = None
    prior_cash = None
    prior_wc = None
    if prior_fy is not None and prior_movements:
        p_rev = Decimal("0.0000")
        p_exp = Decimal("0.0000")
        p_dir_exp = Decimal("0.0000")
        p_cash = Decimal("0.0000")
        p_ca = Decimal("0.0000")
        p_cl = Decimal("0.0000")
        for pm in prior_movements:
            p_led = pm.ledger
            p_cls = p_led.account_group.classification
            p_sec, _, p_wc = mappings[p_led.id]
            p_period = pm.period_debit - pm.period_credit
            p_close = pm.closing_signed
            if p_cls == "INCOME":
                p_rev += -p_period
            elif p_cls == "EXPENSE":
                p_exp += p_period
                if p_sec == "COST_OF_GOODS_OR_DIRECT_EXPENSE":
                    p_dir_exp += p_period
            if p_led.ledger_type in ("CASH", "BANK") or p_led.account_group.code in ("CASH", "BANK"):
                p_cash += p_close
            if p_sec == "CURRENT_ASSET" or (p_wc and p_cls == "ASSET"):
                p_ca += p_close
            elif p_sec == "CURRENT_LIABILITY" or (p_wc and p_cls == "LIABILITY"):
                p_cl += -p_close
        prior_rev = p_rev
        prior_exp = p_exp
        prior_gp = p_rev - p_dir_exp
        prior_np = p_rev - p_exp
        prior_cash = p_cash
        prior_wc = p_ca - p_cl

    kpis = [
        ExecutiveKpiMetricResponse(
            key="total_revenue",
            label="Total Revenue",
            value=str(_q2(total_revenue)),
            previous_value=str(_q2(prior_rev)) if prior_rev is not None else None,
            change_pct=_pct_change(total_revenue, prior_rev),
        ),
        ExecutiveKpiMetricResponse(
            key="total_expenses",
            label="Total Expenses",
            value=str(_q2(total_expenses)),
            previous_value=str(_q2(prior_exp)) if prior_exp is not None else None,
            change_pct=_pct_change(total_expenses, prior_exp),
        ),
        ExecutiveKpiMetricResponse(
            key="gross_profit",
            label="Gross Profit",
            value=str(_q2(gross_profit)),
            previous_value=str(_q2(prior_gp)) if prior_gp is not None else None,
            change_pct=_pct_change(gross_profit, prior_gp),
        ),
        ExecutiveKpiMetricResponse(
            key="net_profit",
            label="Net Profit",
            value=str(_q2(net_profit)),
            previous_value=str(_q2(prior_np)) if prior_np is not None else None,
            change_pct=_pct_change(net_profit, prior_np),
        ),
        ExecutiveKpiMetricResponse(
            key="net_profit_margin",
            label="Net Profit Margin",
            value=str(net_margin_pct if net_margin_pct is not None else Decimal("0.00")),
            unit="PERCENT",
        ),
        ExecutiveKpiMetricResponse(
            key="cash_and_bank_balance",
            label="Cash & Bank Balance",
            value=str(_q2(cash_close)),
            previous_value=str(_q2(prior_cash)) if prior_cash is not None else None,
            change_pct=_pct_change(cash_close, prior_cash),
        ),
        ExecutiveKpiMetricResponse(
            key="accounts_receivable",
            label="Accounts Receivable",
            value=str(_q2(ar_balance)),
        ),
        ExecutiveKpiMetricResponse(
            key="accounts_payable",
            label="Accounts Payable",
            value=str(_q2(ap_balance)),
        ),
        ExecutiveKpiMetricResponse(
            key="working_capital",
            label="Working Capital",
            value=str(_q2(working_capital)),
            previous_value=str(_q2(prior_wc)) if prior_wc is not None else None,
            change_pct=_pct_change(working_capital, prior_wc),
        ),
        ExecutiveKpiMetricResponse(
            key="gst_liability",
            label="Net GST Liability",
            value=str(_q2(gst_liability)),
        ),
    ]

    # Monthly posted GL buckets
    month_keys = _month_keys_between(fy.start_date, eff_as_of)
    monthly_acc: dict[str, dict[str, Decimal]] = {
        mk: {
            "rev": Decimal("0"),
            "exp": Decimal("0"),
            "dir_exp": Decimal("0"),
            "cash_in": Decimal("0"),
            "cash_out": Decimal("0"),
            "wc_delta": Decimal("0"),
        }
        for mk in month_keys
    }

    je_rows = list(
        db.scalars(
            select(JournalEntry).where(
                JournalEntry.organization_id == ctx.organization.id,
                JournalEntry.company_id == company.id,
                JournalEntry.financial_year_id == fy.id,
                JournalEntry.entry_date >= fy.start_date,
                JournalEntry.entry_date <= eff_as_of,
            )
        ).all()
    )
    cc_actuals: dict[uuid.UUID, Decimal] = defaultdict(Decimal)

    for je in je_rows:
        je_ledger = ledger_lookup.get(je.ledger_id)
        if je_ledger is None:
            continue
        ym = f"{je.entry_date.year:04d}-{je.entry_date.month:02d}"
        if ym not in monthly_acc:
            continue
        bucket = monthly_acc[ym]
        cls = je_ledger.account_group.classification
        grp_code = je_ledger.account_group.code
        section, _, is_wc = mappings[je_ledger.id]
        net_dr_cr = je.base_debit_amount - je.base_credit_amount

        if cls == "INCOME":
            bucket["rev"] += -net_dr_cr
        elif cls == "EXPENSE":
            bucket["exp"] += net_dr_cr
            if section == "COST_OF_GOODS_OR_DIRECT_EXPENSE":
                bucket["dir_exp"] += net_dr_cr
            if je.cost_centre_id is not None:
                cc_actuals[je.cost_centre_id] += net_dr_cr

        if je_ledger.ledger_type in ("CASH", "BANK") or grp_code in ("CASH", "BANK"):
            bucket["cash_in"] += je.base_debit_amount
            bucket["cash_out"] += je.base_credit_amount

        if section in ("CURRENT_ASSET", "CURRENT_LIABILITY") or (
            is_wc and cls in ("ASSET", "LIABILITY")
        ):
            bucket["wc_delta"] += net_dr_cr

    running_cash = cash_open
    running_wc = wc_open
    monthly_series: list[ExecutiveMonthlyPointResponse] = []
    for mk in month_keys:
        b = monthly_acc[mk]
        running_cash += b["cash_in"] - b["cash_out"]
        running_wc += b["wc_delta"]
        m_gp = b["rev"] - b["dir_exp"]
        m_np = b["rev"] - b["exp"]
        monthly_series.append(
            ExecutiveMonthlyPointResponse(
                month=mk,
                label=_month_label(mk),
                revenue=str(_q2(b["rev"])),
                expenses=str(_q2(b["exp"])),
                gross_profit=str(_q2(m_gp)),
                net_profit=str(_q2(m_np)),
                cash_inflow=str(_q2(b["cash_in"])),
                cash_outflow=str(_q2(b["cash_out"])),
                cash_balance=str(_q2(running_cash)),
                working_capital=str(_q2(running_wc)),
            )
        )

    # Compositions
    rev_items.sort(key=lambda pair: pair[1], reverse=True)
    exp_items.sort(key=lambda pair: pair[1], reverse=True)
    rev_den = sum((v for _, v in rev_items if v > 0), Decimal("0"))
    exp_den = sum((v for _, v in exp_items if v > 0), Decimal("0"))

    revenue_composition = [
        ExecutiveBreakdownItemResponse(
            id=str(led.id),
            code=led.code,
            name=led.name,
            amount=str(_q2(amt)),
            share_pct=str(_q2((amt / rev_den) * Decimal("100"))) if rev_den > 0 else "0.00",
        )
        for led, amt in rev_items[:8]
    ]
    expense_composition = [
        ExecutiveBreakdownItemResponse(
            id=str(led.id),
            code=led.code,
            name=led.name,
            amount=str(_q2(amt)),
            share_pct=str(_q2((amt / exp_den) * Decimal("100"))) if exp_den > 0 else "0.00",
        )
        for led, amt in exp_items[:8]
    ]

    ageing_comparison = [
        ExecutiveAgeingBucketResponse(
            bucket="0-30 Days",
            receivables=str(_q2(Decimal(ar_ageing.total_0_30))),
            payables=str(_q2(Decimal(ap_ageing.total_0_30))),
        ),
        ExecutiveAgeingBucketResponse(
            bucket="31-60 Days",
            receivables=str(_q2(Decimal(ar_ageing.total_31_60))),
            payables=str(_q2(Decimal(ap_ageing.total_31_60))),
        ),
        ExecutiveAgeingBucketResponse(
            bucket="61-90 Days",
            receivables=str(_q2(Decimal(ar_ageing.total_61_90))),
            payables=str(_q2(Decimal(ap_ageing.total_61_90))),
        ),
        ExecutiveAgeingBucketResponse(
            bucket="91-180 Days",
            receivables=str(_q2(Decimal(ar_ageing.total_91_180))),
            payables=str(_q2(Decimal(ap_ageing.total_91_180))),
        ),
        ExecutiveAgeingBucketResponse(
            bucket="180+ Days",
            receivables=str(_q2(Decimal(ar_ageing.total_over_180))),
            payables=str(_q2(Decimal(ap_ageing.total_over_180))),
        ),
    ]

    # Customer / supplier concentration (prefer posted GST invoices, fallback to Debtor/Creditor balances)
    customer_concentration = _build_party_concentration(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        fy_id=fy.id,
        side="CUSTOMER",
        fallback_ageing=ar_ageing.rows,
    )
    supplier_concentration = _build_party_concentration(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        fy_id=fy.id,
        side="SUPPLIER",
        fallback_ageing=ap_ageing.rows,
    )

    # Budget vs Actual (from CostBudget + posted cost-centre GL)
    budgets = list(
        db.scalars(
            select(CostBudget).where(
                CostBudget.organization_id == ctx.organization.id,
                CostBudget.company_id == company.id,
                CostBudget.financial_year_id == fy.id,
                CostBudget.status == "APPROVED",
            )
        ).all()
    )
    cc_map = {
        cc.id: cc
        for cc in db.scalars(
            select(CostCentre).where(CostCentre.company_id == company.id)
        ).all()
    }
    budget_by_cc: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for bud in budgets:
        budget_by_cc[bud.cost_centre_id] += bud.total_budget_amount

    all_cc_ids = set(budget_by_cc.keys()) | set(cc_actuals.keys())
    budget_vs_actual = [
        ExecutiveBreakdownItemResponse(
            id=str(cc_id),
            code=cc_map[cc_id].code if cc_id in cc_map else None,
            name=cc_map[cc_id].name if cc_id in cc_map else "Cost Centre",
            amount=str(_q2(budget_by_cc.get(cc_id, Decimal("0")))),
            secondary_amount=str(_q2(cc_actuals.get(cc_id, Decimal("0")))),
        )
        for cc_id in sorted(
            all_cc_ids,
            key=lambda cid_item: max(
                budget_by_cc.get(cid_item, Decimal("0")),
                abs(cc_actuals.get(cid_item, Decimal("0"))),
            ),
            reverse=True,
        )[:8]
    ]

    # Ratios
    total_liab_debt = current_liabilities + non_current_liabilities
    ratios = ExecutiveRatiosResponse(
        current_ratio=(
            str(_q2(current_assets / current_liabilities))
            if current_liabilities > Decimal("0")
            else None
        ),
        quick_ratio=(
            str(_q2((current_assets - inventory_balance) / current_liabilities))
            if current_liabilities > Decimal("0")
            else None
        ),
        debt_to_equity=(
            str(_q2(total_liab_debt / total_equity))
            if total_equity > Decimal("0")
            else None
        ),
        gross_margin_pct=str(gross_margin_pct) if gross_margin_pct is not None else None,
        net_margin_pct=str(net_margin_pct) if net_margin_pct is not None else None,
        working_capital=str(_q2(working_capital)),
    )

    # Operational queue (permission-gated)
    perms = ctx.permissions
    today = date.today()
    today_vouchers = 0
    pending_approvals = 0
    unposted_vouchers = 0
    recent_vouchers: list[ExecutiveRecentVoucherResponse] = []
    if "voucher:read" in perms:
        today_vouchers = int(
            db.scalar(
                select(func.count(Voucher.id)).where(
                    Voucher.company_id == company.id,
                    Voucher.financial_year_id == fy.id,
                    Voucher.voucher_date == today,
                )
            )
            or 0
        )
        pending_approvals = int(
            db.scalar(
                select(func.count(Voucher.id)).where(
                    Voucher.company_id == company.id,
                    Voucher.financial_year_id == fy.id,
                    Voucher.status == "VALIDATED",
                )
            )
            or 0
        )
        unposted_vouchers = int(
            db.scalar(
                select(func.count(Voucher.id)).where(
                    Voucher.company_id == company.id,
                    Voucher.financial_year_id == fy.id,
                    Voucher.status.in_(("DRAFT", "VALIDATED", "APPROVED")),
                )
            )
            or 0
        )
        recent_rows = list(
            db.scalars(
                select(Voucher)
                .where(
                    Voucher.company_id == company.id,
                    Voucher.financial_year_id == fy.id,
                )
                .order_by(Voucher.created_at.desc())
                .limit(10)
            ).all()
        )
        recent_vouchers = [
            ExecutiveRecentVoucherResponse(
                id=v.id,
                voucher_type=v.voucher_type,
                voucher_number=v.voucher_number,
                status=v.status,
                voucher_date=v.voucher_date,
                total_debit=str(_q2(v.total_debit)),
                narration=v.narration,
            )
            for v in recent_rows
        ]

    unreconciled_bank = 0
    unclassified_bank = 0
    if "banking:read" in perms:
        unreconciled_bank = int(
            db.scalar(
                select(func.count(BankStatementLine.id)).where(
                    BankStatementLine.company_id == company.id,
                    BankStatementLine.match_status.in_(("UNMATCHED", "PARTIALLY_MATCHED")),
                )
            )
            or 0
        )
        unclassified_bank = int(
            db.scalar(
                select(func.count(BankStatementLine.id)).where(
                    BankStatementLine.company_id == company.id,
                    BankStatementLine.match_status.in_(("UNMATCHED", "EXCEPTION")),
                )
            )
            or 0
        )

    gst_exceptions = int(
        db.scalar(
            select(func.count(GstReconciliationRecord.id)).where(
                GstReconciliationRecord.company_id == company.id,
                GstReconciliationRecord.match_status != "MATCHED",
            )
        )
        or 0
    )

    overdue_ar = sum(
        1
        for r in ar_ageing.rows
        if Decimal(r.bucket_31_60) + Decimal(r.bucket_61_90) + Decimal(r.bucket_91_180) + Decimal(r.bucket_over_180)
        > Decimal("0")
    )
    overdue_ap = sum(
        1
        for r in ap_ageing.rows
        if Decimal(r.bucket_31_60) + Decimal(r.bucket_61_90) + Decimal(r.bucket_91_180) + Decimal(r.bucket_over_180)
        > Decimal("0")
    )

    warnings: list[ExecutiveWarningResponse] = []
    if working_capital < Decimal("0"):
        warnings.append(
            ExecutiveWarningResponse(
                severity="critical",
                code="NEGATIVE_WORKING_CAPITAL",
                title="Negative Working Capital",
                detail=f"Current liabilities exceed current assets by {_q2(abs(working_capital))}.",
                href="/reports/statements",
            )
        )
    if cash_close < Decimal("0"):
        warnings.append(
            ExecutiveWarningResponse(
                severity="critical",
                code="NEGATIVE_CASH_POSITION",
                title="Overdrawn Cash / Bank Position",
                detail=f"Net cash and bank ledger balance is {_q2(cash_close)}.",
                href="/banking/cash-flow",
            )
        )
    if unposted_vouchers > 0:
        warnings.append(
            ExecutiveWarningResponse(
                severity="warning",
                code="UNPOSTED_VOUCHERS",
                title=f"{unposted_vouchers} Unposted Voucher(s)",
                detail="Draft or validated vouchers remain outside posted General Ledger balances.",
                href="/vouchers",
            )
        )
    if unreconciled_bank > 0:
        warnings.append(
            ExecutiveWarningResponse(
                severity="warning",
                code="UNRECONCILED_BANK_LINES",
                title=f"{unreconciled_bank} Unreconciled Bank Line(s)",
                detail="Imported bank statement entries require matching or authorization.",
                href="/banking/reconciliation",
            )
        )
    if gst_exceptions > 0:
        warnings.append(
            ExecutiveWarningResponse(
                severity="warning",
                code="GST_RECON_MISMATCHES",
                title=f"{gst_exceptions} GST Reconciliation Exception(s)",
                detail="GSTR-2B / books reconciliation detected variances requiring review.",
                href="/gst/returns",
            )
        )
    if abs(suspense_balance) > Decimal("0") or unclassified_bank > 0:
        warnings.append(
            ExecutiveWarningResponse(
                severity="info",
                code="SUSPENSE_ITEMS",
                title="Suspense & Unclassified Items Open",
                detail=f"Net suspense GL balance is {_q2(suspense_balance)} with {unclassified_bank} unclassified bank line(s).",
                href="/suspense",
            )
        )

    return ExecutiveSummaryResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        financial_year_label=fy.label,
        comparative_fy_label=prior_fy.label if prior_fy else None,
        as_of_date=eff_as_of,
        currency_code=company.base_currency,
        kpis=kpis,
        monthly_series=monthly_series,
        revenue_composition=revenue_composition,
        expense_composition=expense_composition,
        ageing_comparison=ageing_comparison,
        customer_concentration=customer_concentration,
        supplier_concentration=supplier_concentration,
        budget_vs_actual=budget_vs_actual,
        ratios=ratios,
        operational=ExecutiveOperationalSummaryResponse(
            today_vouchers_count=today_vouchers,
            pending_approvals_count=pending_approvals,
            unposted_vouchers_count=unposted_vouchers,
            unreconciled_bank_lines_count=unreconciled_bank,
            unclassified_bank_lines_count=unclassified_bank,
            suspense_debit=str(_q2(suspense_debit)),
            suspense_credit=str(_q2(suspense_credit)),
            suspense_balance=str(_q2(suspense_balance)),
            suspense_items_count=unclassified_bank,
            overdue_receivables_count=overdue_ar,
            overdue_payables_count=overdue_ap,
            gst_exceptions_count=gst_exceptions,
            fy_status=fy.status,
            recent_vouchers=recent_vouchers,
        ),
        warnings=warnings,
    )


def _build_party_concentration(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    fy_id: uuid.UUID,
    side: str,
    fallback_ageing: list[AgeingRowResponse],
) -> list[ExecutiveBreakdownItemResponse]:
    doc_types = ("SALES_INVOICE", "CREDIT_NOTE") if side == "CUSTOMER" else ("PURCHASE_BILL", "DEBIT_NOTE")
    invoices = list(
        db.scalars(
            select(GstInvoice)
            .options(joinedload(GstInvoice.party))
            .where(
                GstInvoice.organization_id == organization_id,
                GstInvoice.company_id == company_id,
                GstInvoice.financial_year_id == fy_id,
                GstInvoice.status == "POSTED",
                GstInvoice.document_type.in_(doc_types),
            )
        ).all()
    )
    if invoices:
        totals: dict[str, Decimal] = defaultdict(Decimal)
        names: dict[str, str] = {}
        for inv in invoices:
            pid = str(inv.party_id)
            names[pid] = inv.party.legal_name if inv.party else "Party"
            sign = Decimal("-1") if inv.document_type in ("CREDIT_NOTE", "DEBIT_NOTE") else Decimal("1")
            totals[pid] += inv.grand_total * sign
        positive = [(pid, amt) for pid, amt in totals.items() if amt > Decimal("0")]
        positive.sort(key=lambda p: p[1], reverse=True)
        grand = sum((amt for _, amt in positive), Decimal("0"))
        return [
            ExecutiveBreakdownItemResponse(
                id=pid,
                name=names[pid],
                amount=str(_q2(amt)),
                share_pct=str(_q2((amt / grand) * Decimal("100"))) if grand > 0 else "0.00",
            )
            for pid, amt in positive[:6]
        ]

    # Fallback: real Debtor/Creditor outstanding balances from ageing rows
    rows = [r for r in fallback_ageing if Decimal(r.outstanding_amount) > Decimal("0")]
    rows.sort(key=lambda r: Decimal(r.outstanding_amount), reverse=True)
    grand = sum((Decimal(r.outstanding_amount) for r in rows), Decimal("0"))
    return [
        ExecutiveBreakdownItemResponse(
            id=str(r.ledger_id),
            code=r.ledger_code,
            name=r.ledger_name,
            amount=str(_q2(Decimal(r.outstanding_amount))),
            share_pct=(
                str(_q2((Decimal(r.outstanding_amount) / grand) * Decimal("100")))
                if grand > 0
                else "0.00"
            ),
        )
        for r in rows[:6]
    ]


def build_suspense_workbench(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
) -> SuspenseWorkbenchResponse:
    """Collect real suspense ledger entries and unresolved/exception bank statement items."""
    fy = _resolve_fy(db, ctx=ctx, company=company, financial_year_id=financial_year_id)
    movements = _compute_ledger_movements(
        db,
        ctx=ctx,
        company=company,
        fy=fy,
        from_date=fy.start_date,
        to_date=fy.end_date,
    )
    suspense_ledgers = {
        m.ledger.id: m.ledger
        for m in movements
        if "SUSPENSE" in m.ledger.name.upper() or "SUSPENSE" in m.ledger.code.upper()
    }

    today = date.today()
    items: list[SuspenseItemResponse] = []
    total_dr = Decimal("0.0000")
    total_cr = Decimal("0.0000")
    buckets: dict[str, Decimal] = {
        "0-30 Days": Decimal("0"),
        "31-60 Days": Decimal("0"),
        "61-90 Days": Decimal("0"),
        "90+ Days": Decimal("0"),
    }
    monthly_move: dict[str, Decimal] = defaultdict(Decimal)

    if suspense_ledgers:
        je_rows = list(
            db.scalars(
                select(JournalEntry)
                .where(
                    JournalEntry.organization_id == ctx.organization.id,
                    JournalEntry.company_id == company.id,
                    JournalEntry.financial_year_id == fy.id,
                    JournalEntry.ledger_id.in_(list(suspense_ledgers.keys())),
                )
                .order_by(JournalEntry.entry_date.desc())
            ).all()
        )
        for je in je_rows:
            led = suspense_ledgers[je.ledger_id]
            age = max((today - je.entry_date).days, 0)
            amt = max(je.base_debit_amount, je.base_credit_amount)
            total_dr += je.base_debit_amount
            total_cr += je.base_credit_amount
            b_key = (
                "0-30 Days"
                if age <= 30
                else "31-60 Days"
                if age <= 60
                else "61-90 Days"
                if age <= 90
                else "90+ Days"
            )
            buckets[b_key] += amt
            monthly_move[f"{je.entry_date.year:04d}-{je.entry_date.month:02d}"] += (
                je.base_debit_amount - je.base_credit_amount
            )
            items.append(
                SuspenseItemResponse(
                    id=str(je.id),
                    source_type="GL_ENTRY",
                    txn_date=je.entry_date,
                    reference=je.voucher_number,
                    description=f"Posted to {led.name} ({je.voucher_type})",
                    ledger_id=led.id,
                    ledger_name=led.name,
                    debit_amount=str(_q2(je.base_debit_amount)),
                    credit_amount=str(_q2(je.base_credit_amount)),
                    age_days=age,
                    status="GL_SUSPENSE",
                    suggested_action="Pass adjustment journal to reclassify out of suspense",
                )
            )

    if "banking:read" in ctx.permissions:
        bank_lines = list(
            db.scalars(
                select(BankStatementLine)
                .where(
                    BankStatementLine.organization_id == ctx.organization.id,
                    BankStatementLine.company_id == company.id,
                    BankStatementLine.match_status.in_(("UNMATCHED", "EXCEPTION")),
                )
                .order_by(BankStatementLine.txn_date.desc())
                .limit(100)
            ).all()
        )
        for line in bank_lines:
            age = max((today - line.txn_date).days, 0)
            dr = line.amount if line.direction == "DR" else Decimal("0.00")
            cr = line.amount if line.direction == "CR" else Decimal("0.00")
            total_dr += dr
            total_cr += cr
            b_key = (
                "0-30 Days"
                if age <= 30
                else "31-60 Days"
                if age <= 60
                else "61-90 Days"
                if age <= 90
                else "90+ Days"
            )
            buckets[b_key] += line.amount
            monthly_move[f"{line.txn_date.year:04d}-{line.txn_date.month:02d}"] += dr - cr
            items.append(
                SuspenseItemResponse(
                    id=str(line.id),
                    source_type="BANK_STATEMENT_LINE",
                    txn_date=line.txn_date,
                    reference=line.reference_number,
                    description=line.description,
                    debit_amount=str(_q2(dr)),
                    credit_amount=str(_q2(cr)),
                    age_days=age,
                    status=line.match_status,
                    suggested_action="Review in Bank Reconciliation & match or authorize ledger posting",
                )
            )

    items.sort(key=lambda item: item.age_days, reverse=True)
    return SuspenseWorkbenchResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        currency_code=company.base_currency,
        total_debit=str(_q2(total_dr)),
        total_credit=str(_q2(total_cr)),
        net_balance=str(_q2(total_dr - total_cr)),
        unresolved_count=len(items),
        ageing_buckets=[
            ExecutiveBreakdownItemResponse(name=k, amount=str(_q2(v)))
            for k, v in buckets.items()
        ],
        movement_series=[
            ExecutiveBreakdownItemResponse(name=_month_label(ym), code=ym, amount=str(_q2(val)))
            for ym, val in sorted(monthly_move.items())
        ],
        items=items,
    )
