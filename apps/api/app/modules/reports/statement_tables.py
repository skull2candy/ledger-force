"""Shared spreadsheet and PDF rows for accounting statements."""

from decimal import Decimal

from app.modules.ledger.schemas import TrialBalanceResponse
from app.modules.reports.export import ReportTable
from app.modules.reports.schemas import (
    BalanceSheetResponse,
    CashFlowResponse,
    ProfitAndLossResponse,
    StatementSectionGroupResponse,
)


def trial_balance_table(report: TrialBalanceResponse) -> ReportTable:
    return ReportTable(
        headers=[
            "Code", "Ledger", "Group", "Open Dr", "Open Cr", "Period Dr", "Period Cr",
            "Close Dr", "Close Cr",
        ],
        rows=[
            [
                row.ledger_code, row.ledger_name, row.account_group_name, row.opening_debit,
                row.opening_credit, row.period_debit, row.period_credit, row.closing_debit,
                row.closing_credit,
            ]
            for row in report.rows
        ],
        totals_row=[
            "Total", "", "", report.total_opening_debit, report.total_opening_credit,
            report.total_period_debit, report.total_period_credit, report.total_closing_debit,
            report.total_closing_credit,
        ],
        amount_columns=(3, 4, 5, 6, 7, 8),
    )


def balance_sheet_table(report: BalanceSheetResponse) -> ReportTable:
    return _statement_table(
        groups=[
            ("Equity and liabilities", report.equity_and_liabilities),
            ("Assets", report.assets),
        ],
        totals=[
            ("Total equity and liabilities", report.total_equity_and_liabilities,
             report.comparative_total_equity_and_liabilities),
            ("Total assets", report.total_assets, report.comparative_total_assets),
            ("Difference", report.difference, None),
        ],
        comparative=report.comparative_as_of_date is not None,
    )


def profit_and_loss_table(report: ProfitAndLossResponse) -> ReportTable:
    comparative = report.comparative_from_date is not None
    return _statement_table(
        groups=[("Income", report.income_sections), ("Expenses", report.expense_sections)],
        totals=[
            ("Total income", report.total_income,
             _comparative_total(report.income_sections) if comparative else None),
            ("Total expenses", report.total_expense,
             _comparative_total(report.expense_sections) if comparative else None),
            ("Gross profit", report.gross_profit, None),
            ("Net profit / loss", report.net_profit, report.comparative_net_profit),
        ],
        comparative=comparative,
    )


def cash_flow_table(report: CashFlowResponse) -> ReportTable:
    rows: list[list[str]] = []
    for activity, items, net in (
        ("Operating", report.operating_items, report.net_operating),
        ("Investing", report.investing_items, report.net_investing),
        ("Financing", report.financing_items, report.net_financing),
    ):
        rows.extend([activity, item.label, item.amount] for item in items)
        rows.append([activity, "Net cash", net])
    rows.extend([
        ["", "Opening cash and equivalents", report.opening_cash_and_equivalents],
        ["", "Net change in cash", report.net_change_in_cash],
        ["", "Computed closing cash", report.computed_closing_cash],
    ])
    return ReportTable(
        headers=["Activity", "Item", "Amount"],
        rows=rows,
        totals_row=["", "Closing cash and equivalents", report.closing_cash_and_equivalents],
        amount_columns=(2,),
    )


def _comparative_total(sections: list[StatementSectionGroupResponse]) -> str:
    return str(sum((Decimal(section.comparative_total or "0") for section in sections), Decimal(0)))


def _statement_table(
    *,
    groups: list[tuple[str, list[StatementSectionGroupResponse]]],
    totals: list[tuple[str, str, str | None]],
    comparative: bool,
) -> ReportTable:
    rows = [
        [
            side, section.label, item.ledger_name, item.amount,
            *([item.comparative_amount or ""] if comparative else []),
        ]
        for side, sections in groups
        for section in sections
        for item in section.items
    ]
    rows.extend(
        ["", "", label, amount, *([prior or ""] if comparative else [])]
        for label, amount, prior in totals
    )
    return ReportTable(
        headers=["Side", "Section", "Particulars", "Current"]
        + (["Comparative"] if comparative else []),
        rows=rows[:-1],
        totals_row=rows[-1],
        amount_columns=(3, 4) if comparative else (3,),
    )
