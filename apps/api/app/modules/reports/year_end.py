"""Full-year ledger checks and the year-end accounts workbook."""

from dataclasses import dataclass
from typing import Literal, cast

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.context import TenantContext
from app.modules.banking.models import BankStatementLine
from app.modules.companies.models import Company, FinancialYear
from app.modules.ledger.models import Voucher
from app.modules.ledger.schemas import TrialBalanceResponse
from app.modules.ledger.service import compute_trial_balance
from app.modules.reports.export import ReportTable, build_accounts_workbook
from app.modules.reports.schemas import (
    BalanceSheetResponse,
    CashFlowResponse,
    YearEndReviewResponse,
)
from app.modules.reports.service import (
    get_balance_sheet,
    get_cash_flow_statement,
    get_profit_and_loss,
)
from app.modules.reports.statement_tables import (
    balance_sheet_table,
    cash_flow_table,
    profit_and_loss_table,
    trial_balance_table,
)


@dataclass(slots=True)
class YearEndAccounts:
    review: YearEndReviewResponse
    trial_balance: TrialBalanceResponse
    balance_sheet: BalanceSheetResponse
    cash_flow: CashFlowResponse


def load_year_end_accounts(
    db: Session, *, ctx: TenantContext, company: Company, year: FinancialYear
) -> YearEndAccounts:
    trial = compute_trial_balance(db, ctx=ctx, company=company, financial_year_id=year.id)
    balance = get_balance_sheet(db, ctx=ctx, company=company, financial_year_id=year.id)
    cash_flow = get_cash_flow_statement(
        db, ctx=ctx, company=company, financial_year_id=year.id, method="DIRECT"
    )
    unposted = db.scalar(
        select(func.count(Voucher.id)).where(
            Voucher.organization_id == company.organization_id,
            Voucher.company_id == company.id,
            Voucher.financial_year_id == year.id,
            Voucher.status.in_(("DRAFT", "VALIDATED", "APPROVED")),
        )
    ) or 0
    imported, unreconciled = db.execute(
        select(
            func.count(BankStatementLine.id),
            func.count(BankStatementLine.id).filter(BankStatementLine.match_status != "MATCHED"),
        ).where(
            BankStatementLine.organization_id == company.organization_id,
            BankStatementLine.company_id == company.id,
            BankStatementLine.txn_date.between(year.start_date, year.end_date),
            BankStatementLine.match_status != "DUPLICATE_SKIPPED",
        )
    ).one()
    return YearEndAccounts(
        review=YearEndReviewResponse(
            financial_year_id=year.id,
            label=year.label,
            status=cast(Literal["OPEN", "LOCKED", "CLOSED"], year.status),
            start_date=year.start_date,
            end_date=year.end_date,
            trial_balance_balanced=trial.is_balanced,
            balance_sheet_reconciled=balance.is_reconciled,
            cash_flow_reconciled=cash_flow.is_reconciled,
            unposted_vouchers=unposted,
            imported_bank_lines=imported,
            unreconciled_bank_lines=unreconciled,
            is_ready=(
                trial.is_balanced
                and balance.is_reconciled
                and cash_flow.is_reconciled
                and unposted == 0
                and unreconciled == 0
            ),
        ),
        trial_balance=trial,
        balance_sheet=balance,
        cash_flow=cash_flow,
    )


def export_year_end_accounts(
    db: Session, *, ctx: TenantContext, company: Company, year: FinancialYear
) -> bytes:
    accounts = load_year_end_accounts(db, ctx=ctx, company=company, year=year)
    review = accounts.review
    pnl = get_profit_and_loss(db, ctx=ctx, company=company, financial_year_id=year.id)
    review_table = ReportTable(
        headers=["Check", "Result"],
        rows=[
            ["Period status", review.status],
            ["Trial balance", "Balanced" if review.trial_balance_balanced else "Review difference"],
            ["Balance sheet", "Reconciled" if review.balance_sheet_reconciled else "Review difference"],
            ["Direct cash flow", "Reconciled" if review.cash_flow_reconciled else "Review difference"],
            ["Unposted vouchers", str(review.unposted_vouchers)],
            ["Imported bank lines", str(review.imported_bank_lines)],
            ["Unreconciled bank lines", str(review.unreconciled_bank_lines)],
        ],
    )
    return build_accounts_workbook(
        f"{company.name} | {year.start_date} to {year.end_date} | {company.base_currency}",
        [
            ("Year-end review", review_table),
            ("Balance Sheet", balance_sheet_table(accounts.balance_sheet)),
            ("Profit and Loss", profit_and_loss_table(pnl)),
            ("Trial Balance", trial_balance_table(accounts.trial_balance)),
            ("Cash Flow", cash_flow_table(accounts.cash_flow)),
        ],
    )
