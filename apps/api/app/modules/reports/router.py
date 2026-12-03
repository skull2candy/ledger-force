"""Financial Reporting, Configurable Mappings, Reconciliation, Executive Intelligence, and Export API routes."""

from datetime import date
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.core.exceptions import AppError
from app.modules.companies.service import get_authorized_company
from app.modules.ledger.schemas import TrialBalanceResponse
from app.modules.ledger.service import compute_trial_balance
from app.modules.reports.executive import build_executive_summary, build_suspense_workbench
from app.modules.reports.export import build_excel_workbook, build_pdf_report
from app.modules.reports.schemas import (
    AgeingReportResponse,
    BalanceSheetResponse,
    CashFlowMethod,
    CashFlowResponse,
    CostCentreReportResponse,
    DayBookRowResponse,
    ExecutiveSummaryResponse,
    FundFlowResponse,
    GroupSummaryResponse,
    LedgerStatementResponse,
    ProfitAndLossResponse,
    ReportAccountMappingResponse,
    ReportAccountMappingUpsertRequest,
    SuspenseWorkbenchResponse,
)
from app.modules.reports.service import (
    get_ageing_report,
    get_balance_sheet,
    get_cash_flow_statement,
    get_cost_centre_report,
    get_day_book,
    get_fund_flow_statement,
    get_group_summary,
    get_ledger_statement,
    get_profit_and_loss,
    list_report_mappings,
    seed_default_report_mappings,
    upsert_report_mapping,
)

router = APIRouter(tags=["financial-reports"])


@router.get(
    "/companies/{company_id}/reports/mappings",
    response_model=list[ReportAccountMappingResponse],
)
def get_report_mappings_endpoint(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> list[ReportAccountMappingResponse]:
    """List configurable financial statement & cash-flow mappings for a company."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_report_mappings(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
    )


@router.post("/companies/{company_id}/reports/mappings/seed-defaults")
def seed_report_mappings_endpoint(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Idempotently seed editable report mappings for standard account groups."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    created = seed_default_report_mappings(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
    )
    db.commit()
    return {"created_count": created}


@router.put(
    "/companies/{company_id}/reports/mappings",
    response_model=ReportAccountMappingResponse,
)
def upsert_report_mapping_endpoint(
    company_id: uuid.UUID,
    payload: ReportAccountMappingUpsertRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> ReportAccountMappingResponse:
    """Create or update a configurable statement/cash-flow mapping for a group or ledger."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return upsert_report_mapping(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get(
    "/companies/{company_id}/reports/balance-sheet",
    response_model=BalanceSheetResponse,
)
def balance_sheet_endpoint(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    as_of_date: date | None = Query(default=None),
    comparative_fy_id: uuid.UUID | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> BalanceSheetResponse:
    """Schedule III Balance Sheet with comparative period option."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_balance_sheet(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        as_of_date=as_of_date,
        comparative_fy_id=comparative_fy_id,
        branch_id=branch_id,
    )


@router.get(
    "/companies/{company_id}/reports/profit-and-loss",
    response_model=ProfitAndLossResponse,
)
def profit_and_loss_endpoint(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    comparative_fy_id: uuid.UUID | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    cost_centre_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> ProfitAndLossResponse:
    """Profit & Loss Statement with Gross Profit and comparative period support."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_profit_and_loss(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
        comparative_fy_id=comparative_fy_id,
        branch_id=branch_id,
        cost_centre_id=cost_centre_id,
    )


@router.get(
    "/companies/{company_id}/reports/day-book",
    response_model=list[DayBookRowResponse],
)
def day_book_endpoint(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    voucher_type: str | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    sort_by: str = Query(default="posting_date"),
    sort_order: str = Query(default="desc"),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> list[DayBookRowResponse]:
    """Chronological Day Book / Journal Register of posted vouchers."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_day_book(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
        voucher_type=voucher_type,
        branch_id=branch_id,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get(
    "/companies/{company_id}/reports/general-ledger",
    response_model=LedgerStatementResponse,
)
def general_ledger_endpoint(
    company_id: uuid.UUID,
    ledger_id: uuid.UUID = Query(...),
    financial_year_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    cost_centre_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> LedgerStatementResponse:
    """Running-balance General Ledger / Cash Book / Bank Book statement."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_ledger_statement(
        db,
        ctx=ctx,
        company=company,
        ledger_id=ledger_id,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
        cost_centre_id=cost_centre_id,
    )


@router.get(
    "/companies/{company_id}/reports/group-summary",
    response_model=GroupSummaryResponse,
)
def group_summary_endpoint(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    account_group_id: uuid.UUID | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> GroupSummaryResponse:
    """Account Group summary rolled up across active groups."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_group_summary(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
        account_group_id=account_group_id,
        branch_id=branch_id,
    )


@router.get(
    "/companies/{company_id}/reports/ageing",
    response_model=AgeingReportResponse,
)
def ageing_report_endpoint(
    company_id: uuid.UUID,
    party_type: str = Query(default="RECEIVABLE", pattern="^(RECEIVABLE|PAYABLE)$"),
    financial_year_id: uuid.UUID | None = Query(default=None),
    as_of_date: date | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> AgeingReportResponse:
    """FIFO Receivables or Payables Ageing schedule."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_ageing_report(
        db,
        ctx=ctx,
        company=company,
        party_type=party_type,
        financial_year_id=financial_year_id,
        as_of_date=as_of_date,
        branch_id=branch_id,
    )


@router.get(
    "/companies/{company_id}/reports/cash-flow",
    response_model=CashFlowResponse,
)
def cash_flow_endpoint(
    company_id: uuid.UUID,
    method: CashFlowMethod = Query(default="INDIRECT"),
    financial_year_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> CashFlowResponse:
    """Direct or Indirect Cash Flow Statement."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_cash_flow_statement(
        db,
        ctx=ctx,
        company=company,
        method=method,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
    )


@router.get(
    "/companies/{company_id}/reports/fund-flow",
    response_model=FundFlowResponse,
)
def fund_flow_endpoint(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> FundFlowResponse:
    """Fund Flow Statement reconciled to Working Capital schedule."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_fund_flow_statement(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
    )


@router.get(
    "/companies/{company_id}/reports/cost-centres",
    response_model=CostCentreReportResponse,
)
def cost_centre_report_endpoint(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> CostCentreReportResponse:
    """Cost Centre allocation report."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_cost_centre_report(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
    )


@router.get(
    "/companies/{company_id}/reports/executive-summary",
    response_model=ExecutiveSummaryResponse,
)
def executive_summary_endpoint(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    as_of_date: date | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> ExecutiveSummaryResponse:
    """Real-data financial intelligence aggregation across GL, banking, GST, and budgets."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return build_executive_summary(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        as_of_date=as_of_date,
    )


@router.get(
    "/companies/{company_id}/reports/suspense",
    response_model=SuspenseWorkbenchResponse,
)
def suspense_workbench_endpoint(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> SuspenseWorkbenchResponse:
    """Real-time suspense ledger & unresolved bank exception clearance summary."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return build_suspense_workbench(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
    )


@router.get("/companies/{company_id}/reports/{report_slug}/export")
def export_financial_report_endpoint(
    company_id: uuid.UUID,
    report_slug: str,
    format: str = Query(default="xlsx", pattern="^(xlsx|pdf)$"),
    financial_year_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    as_of_date: date | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    party_type: str = Query(default="RECEIVABLE"),
    method: CashFlowMethod = Query(default="INDIRECT"),
    ledger_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
):
    """Export any financial statement or register as Excel (.xlsx) or printable PDF."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)

    title = f"{company.name} — {report_slug.replace('-', ' ').title()}"
    subtitle = f"Company: {company.code} | Currency: {company.base_currency}"
    headers: list[str]
    rows: list[list[str]]
    totals_row: list[str] | None = None

    if report_slug == "trial-balance":
        tb: TrialBalanceResponse = compute_trial_balance(
            db,
            ctx=ctx,
            company=company,
            financial_year_id=financial_year_id,
            from_date=from_date,
            to_date=to_date,
            branch_id=branch_id,
        )
        subtitle = f"{company.name} ({company.code}) | {tb.financial_year_label} | Currency: {tb.currency_code}"
        headers = ["Code", "Ledger", "Group", "Open Dr", "Open Cr", "Period Dr", "Period Cr", "Close Dr", "Close Cr"]
        rows = [
            [
                r.ledger_code,
                r.ledger_name,
                r.account_group_name,
                r.opening_debit,
                r.opening_credit,
                r.period_debit,
                r.period_credit,
                r.closing_debit,
                r.closing_credit,
            ]
            for r in tb.rows
        ]
        totals_row = [
            "TOTAL",
            "",
            "",
            tb.total_opening_debit,
            tb.total_opening_credit,
            tb.total_period_debit,
            tb.total_period_credit,
            tb.total_closing_debit,
            tb.total_closing_credit,
        ]
    elif report_slug == "balance-sheet":
        bs = get_balance_sheet(
            db,
            ctx=ctx,
            company=company,
            financial_year_id=financial_year_id,
            as_of_date=as_of_date,
            branch_id=branch_id,
        )
        subtitle = f"As of {bs.as_of_date.isoformat()} | Currency: {bs.currency_code}"
        headers = ["Side", "Section", "Ledger", "Amount"]
        rows = []
        for sec in bs.equity_and_liabilities:
            for item in sec.items:
                rows.append(["Equity & Liabilities", sec.label, item.ledger_name, item.amount])
        rows.append(["Equity & Liabilities", "Current Period Net Profit", "Net Profit", bs.current_period_net_profit])
        for sec in bs.assets:
            for item in sec.items:
                rows.append(["Assets", sec.label, item.ledger_name, item.amount])
        totals_row = ["TOTAL", f"Liab+Eq: {bs.total_equity_and_liabilities}", f"Assets: {bs.total_assets}", bs.difference]
    elif report_slug == "profit-and-loss":
        pnl = get_profit_and_loss(
            db,
            ctx=ctx,
            company=company,
            financial_year_id=financial_year_id,
            from_date=from_date,
            to_date=to_date,
            branch_id=branch_id,
        )
        subtitle = f"{pnl.from_date.isoformat()} to {pnl.to_date.isoformat()} | Currency: {pnl.currency_code}"
        headers = ["Side", "Section", "Ledger", "Amount"]
        rows = []
        for sec in pnl.income_sections:
            for item in sec.items:
                rows.append(["Income", sec.label, item.ledger_name, item.amount])
        for sec in pnl.expense_sections:
            for item in sec.items:
                rows.append(["Expense", sec.label, item.ledger_name, item.amount])
        totals_row = ["SUMMARY", f"Gross Profit: {pnl.gross_profit}", f"Total Income: {pnl.total_income}", f"Net Profit: {pnl.net_profit}"]
    elif report_slug == "day-book":
        day_rows = get_day_book(
            db,
            ctx=ctx,
            company=company,
            financial_year_id=financial_year_id,
            from_date=from_date,
            to_date=to_date,
            branch_id=branch_id,
        )
        headers = ["Date", "Number", "Type", "Reference", "Narration", "Debit", "Credit"]
        rows = [
            [
                r.posting_date.isoformat(),
                r.voucher_number or "",
                r.voucher_type,
                r.reference_number or "",
                r.narration or "",
                r.total_debit,
                r.total_credit,
            ]
            for r in day_rows
        ]
        tot_dr = sum((Decimal(r.total_debit) for r in day_rows), Decimal("0"))
        tot_cr = sum((Decimal(r.total_credit) for r in day_rows), Decimal("0"))
        totals_row = ["TOTAL", "", "", "", "", str(tot_dr), str(tot_cr)]
    elif report_slug == "general-ledger":
        if ledger_id is None:
            raise AppError(
                code="LEDGER_ID_REQUIRED",
                message="ledger_id is required to export General Ledger statement.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        gl = get_ledger_statement(
            db,
            ctx=ctx,
            company=company,
            ledger_id=ledger_id,
            financial_year_id=financial_year_id,
            from_date=from_date,
            to_date=to_date,
            branch_id=branch_id,
        )
        subtitle = f"{gl.ledger_code} - {gl.ledger_name} ({gl.from_date} to {gl.to_date})"
        headers = ["Date", "Voucher #", "Type", "Particulars", "Debit", "Credit", "Balance", "Dr/Cr"]
        rows = [
            [
                e.entry_date.isoformat(),
                e.voucher_number,
                e.voucher_type,
                e.particulars,
                e.debit_amount,
                e.credit_amount,
                e.running_balance,
                e.running_direction,
            ]
            for e in gl.entries
        ]
        totals_row = ["CLOSING", "", "", "", gl.total_debit, gl.total_credit, gl.closing_balance, gl.closing_direction]
    elif report_slug == "group-summary":
        gs = get_group_summary(
            db,
            ctx=ctx,
            company=company,
            financial_year_id=financial_year_id,
            from_date=from_date,
            to_date=to_date,
            branch_id=branch_id,
        )
        headers = ["Code", "Group", "Classification", "Open Dr", "Open Cr", "Period Dr", "Period Cr", "Close Dr", "Close Cr"]
        rows = [
            [r.code, r.name, r.classification, r.opening_debit, r.opening_credit, r.period_debit, r.period_credit, r.closing_debit, r.closing_credit]
            for r in gs.rows
        ]
        totals_row = ["TOTAL", "", "", "", "", "", "", gs.total_closing_debit, gs.total_closing_credit]
    elif report_slug == "ageing":
        ag = get_ageing_report(
            db,
            ctx=ctx,
            company=company,
            party_type=party_type,
            financial_year_id=financial_year_id,
            as_of_date=as_of_date,
            branch_id=branch_id,
        )
        headers = ["Code", "Ledger", "0-30", "31-60", "61-90", "91-180", "180+", "Outstanding"]
        rows = [
            [r.ledger_code, r.ledger_name, r.bucket_0_30, r.bucket_31_60, r.bucket_61_90, r.bucket_91_180, r.bucket_over_180, r.outstanding_amount]
            for r in ag.rows
        ]
        totals_row = ["TOTAL", "", ag.total_0_30, ag.total_31_60, ag.total_61_90, ag.total_91_180, ag.total_over_180, ag.total_outstanding]
    elif report_slug == "cash-flow":
        cf = get_cash_flow_statement(
            db,
            ctx=ctx,
            company=company,
            method=method,
            financial_year_id=financial_year_id,
            from_date=from_date,
            to_date=to_date,
            branch_id=branch_id,
        )
        headers = ["Activity", "Item", "Amount"]
        rows = (
            [["Operating", i.label, i.amount] for i in cf.operating_items]
            + [["Investing", i.label, i.amount] for i in cf.investing_items]
            + [["Financing", i.label, i.amount] for i in cf.financing_items]
        )
        totals_row = ["SUMMARY", f"Opening: {cf.opening_cash_and_equivalents}", f"Closing: {cf.closing_cash_and_equivalents}"]
    elif report_slug == "fund-flow":
        ff = get_fund_flow_statement(
            db,
            ctx=ctx,
            company=company,
            financial_year_id=financial_year_id,
            from_date=from_date,
            to_date=to_date,
            branch_id=branch_id,
        )
        headers = ["Category", "Item", "Amount"]
        rows = (
            [["Source", i.label, i.amount] for i in ff.sources_of_funds]
            + [["Application", i.label, i.amount] for i in ff.applications_of_funds]
        )
        totals_row = ["NET FUND FLOW", ff.net_fund_flow, f"WC Change: {ff.net_working_capital_change}"]
    elif report_slug == "cost-centres":
        cc = get_cost_centre_report(
            db,
            ctx=ctx,
            company=company,
            financial_year_id=financial_year_id,
            from_date=from_date,
            to_date=to_date,
            branch_id=branch_id,
        )
        headers = ["Code", "Cost Centre", "Category", "Debit", "Credit", "Net", "Dr/Cr", "Entries"]
        rows = [
            [r.cost_centre_code, r.cost_centre_name, r.category_name, r.total_debit, r.total_credit, r.net_amount, r.net_direction, str(r.entry_count)]
            for r in cc.rows
        ]
        totals_row = ["TOTAL", "", "", cc.total_debit, cc.total_credit, "", "", ""]
    else:
        raise AppError(
            code="UNSUPPORTED_REPORT_EXPORT",
            message=f"Unsupported export report slug: {report_slug}",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if format == "xlsx":
        payload_bytes = build_excel_workbook(
            title=title,
            subtitle=subtitle,
            headers=headers,
            rows=rows,
            totals_row=totals_row,
        )
        return Response(
            content=payload_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{company.code}-{report_slug}.xlsx"'},
        )

    payload_bytes = build_pdf_report(
        title=title,
        subtitle=subtitle,
        headers=headers,
        rows=rows,
        totals_row=totals_row,
    )
    return Response(
        content=payload_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{company.code}-{report_slug}.pdf"'},
    )
