"""Pydantic v2 schemas for Financial Reporting and Configurable Mappings."""

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, model_validator


class YearEndReviewResponse(BaseModel):
    financial_year_id: uuid.UUID
    label: str
    status: Literal["OPEN", "LOCKED", "CLOSED"]
    start_date: date
    end_date: date
    trial_balance_balanced: bool
    balance_sheet_reconciled: bool
    cash_flow_reconciled: bool
    unposted_vouchers: int
    imported_bank_lines: int
    unreconciled_bank_lines: int
    is_ready: bool


ReportStatementSection = Literal[
    "EQUITY_SHARE_CAPITAL",
    "EQUITY_RESERVES",
    "NON_CURRENT_LIABILITY",
    "CURRENT_LIABILITY",
    "NON_CURRENT_ASSET",
    "CURRENT_ASSET",
    "REVENUE_OPERATIONS",
    "OTHER_INCOME",
    "COST_OF_GOODS_OR_DIRECT_EXPENSE",
    "OPERATING_INDIRECT_EXPENSE",
    "UNMAPPED",
]

CashFlowActivity = Literal[
    "OPERATING",
    "INVESTING",
    "FINANCING",
    "CASH_EQUIVALENT",
    "NON_CASH",
]

CashFlowMethod = Literal["INDIRECT", "DIRECT"]


class ReportAccountMappingUpsertRequest(BaseModel):
    """Create or update a configurable statement/cash-flow mapping for a group or ledger."""

    account_group_id: uuid.UUID | None = None
    ledger_id: uuid.UUID | None = None
    statement_section: ReportStatementSection
    cash_flow_activity: CashFlowActivity = "OPERATING"
    is_working_capital: bool = False

    @model_validator(mode="after")
    def validate_single_target(self) -> "ReportAccountMappingUpsertRequest":
        if bool(self.account_group_id) == bool(self.ledger_id):
            raise ValueError("Provide exactly one of account_group_id or ledger_id.")
        return self


class ReportAccountMappingResponse(BaseModel):
    """Serialized report account mapping."""

    id: uuid.UUID
    account_group_id: uuid.UUID | None
    account_group_code: str | None
    account_group_name: str | None
    ledger_id: uuid.UUID | None
    ledger_code: str | None
    ledger_name: str | None
    statement_section: ReportStatementSection
    cash_flow_activity: CashFlowActivity
    is_working_capital: bool


class StatementLineItemResponse(BaseModel):
    """Line item inside Balance Sheet or Profit & Loss."""

    ledger_id: uuid.UUID | None
    ledger_code: str | None
    ledger_name: str
    account_group_name: str
    section: ReportStatementSection
    amount: str
    comparative_amount: str | None = None
    variance: str | None = None


class StatementSectionGroupResponse(BaseModel):
    """Grouped statement section with subtotal."""

    section: ReportStatementSection
    label: str
    total: str
    comparative_total: str | None = None
    items: list[StatementLineItemResponse]


class BalanceSheetResponse(BaseModel):
    """Indian Schedule III compatible Balance Sheet reconciled to GL."""

    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    as_of_date: date
    comparative_as_of_date: date | None
    currency_code: str
    equity_and_liabilities: list[StatementSectionGroupResponse]
    assets: list[StatementSectionGroupResponse]
    current_period_net_profit: str
    comparative_net_profit: str | None
    total_equity_and_liabilities: str
    total_assets: str
    comparative_total_equity_and_liabilities: str | None
    comparative_total_assets: str | None
    difference: str
    is_reconciled: bool


class ProfitAndLossResponse(BaseModel):
    """Indian Schedule III compatible Profit & Loss Statement."""

    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    from_date: date
    to_date: date
    comparative_from_date: date | None
    comparative_to_date: date | None
    currency_code: str
    income_sections: list[StatementSectionGroupResponse]
    expense_sections: list[StatementSectionGroupResponse]
    total_direct_income: str
    total_direct_expense: str
    gross_profit: str
    total_income: str
    total_expense: str
    net_profit: str
    comparative_net_profit: str | None


class DayBookRowResponse(BaseModel):
    """Day book / Journal register row."""

    voucher_id: uuid.UUID
    voucher_number: str | None
    voucher_type: str
    status: str
    posting_date: date
    reference_number: str | None
    narration: str | None
    branch_name: str | None
    total_debit: str
    total_credit: str
    currency_code: str


class LedgerBookEntryResponse(BaseModel):
    """Single General Ledger / Cash Book / Bank Book movement line with running balance."""

    journal_entry_id: uuid.UUID
    voucher_id: uuid.UUID
    voucher_number: str
    voucher_type: str
    entry_date: date
    narration: str | None
    particulars: str
    debit_amount: str
    credit_amount: str
    running_balance: str
    running_direction: Literal["DEBIT", "CREDIT"]


class LedgerStatementResponse(BaseModel):
    """General Ledger / Cash Book / Bank Book statement for a ledger."""

    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    currency_code: str
    from_date: date
    to_date: date
    opening_balance: str
    opening_direction: Literal["DEBIT", "CREDIT"]
    entries: list[LedgerBookEntryResponse]
    total_debit: str
    total_credit: str
    closing_balance: str
    closing_direction: Literal["DEBIT", "CREDIT"]


class GroupSummaryRowResponse(BaseModel):
    """Account Group summary row."""

    account_group_id: uuid.UUID
    code: str
    name: str
    classification: str
    opening_debit: str
    opening_credit: str
    period_debit: str
    period_credit: str
    closing_debit: str
    closing_credit: str


class GroupSummaryResponse(BaseModel):
    """Hierarchical Group Summary report."""

    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    from_date: date
    to_date: date
    currency_code: str
    rows: list[GroupSummaryRowResponse]
    total_closing_debit: str
    total_closing_credit: str


class AgeingRowResponse(BaseModel):
    """FIFO ageing breakdown for a party ledger."""

    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    party_type: Literal["RECEIVABLE", "PAYABLE"]
    outstanding_amount: str
    balance_direction: Literal["DEBIT", "CREDIT"]
    bucket_0_30: str
    bucket_31_60: str
    bucket_61_90: str
    bucket_91_180: str
    bucket_over_180: str


class AgeingReportResponse(BaseModel):
    """Receivables / Payables Ageing analysis."""

    company_id: uuid.UUID
    as_of_date: date
    party_type: Literal["RECEIVABLE", "PAYABLE"]
    currency_code: str
    rows: list[AgeingRowResponse]
    total_outstanding: str
    total_0_30: str
    total_31_60: str
    total_61_90: str
    total_91_180: str
    total_over_180: str


class CashFlowLineItemResponse(BaseModel):
    """Single Cash Flow or Fund Flow item."""

    label: str
    amount: str
    ledger_id: uuid.UUID | None = None


class CashFlowResponse(BaseModel):
    """Cash Flow Statement distinguishing Direct vs Indirect methodology."""

    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    from_date: date
    to_date: date
    method: CashFlowMethod
    currency_code: str
    operating_items: list[CashFlowLineItemResponse]
    investing_items: list[CashFlowLineItemResponse]
    financing_items: list[CashFlowLineItemResponse]
    net_operating: str
    net_investing: str
    net_financing: str
    net_change_in_cash: str
    opening_cash_and_equivalents: str
    closing_cash_and_equivalents: str
    computed_closing_cash: str
    is_reconciled: bool


class WorkingCapitalItemResponse(BaseModel):
    """Working capital change row for Fund Flow reporting."""

    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    category: Literal["CURRENT_ASSET", "CURRENT_LIABILITY"]
    opening_balance: str
    closing_balance: str
    working_capital_change: str


class FundFlowResponse(BaseModel):
    """Fund Flow Statement reconciled to Schedule of Changes in Working Capital."""

    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    from_date: date
    to_date: date
    currency_code: str
    funds_from_operations: str
    sources_of_funds: list[CashFlowLineItemResponse]
    applications_of_funds: list[CashFlowLineItemResponse]
    total_sources: str
    total_applications: str
    net_fund_flow: str
    working_capital_items: list[WorkingCapitalItemResponse]
    net_working_capital_change: str
    is_reconciled: bool


class CostCentreReportRowResponse(BaseModel):
    """Cost Centre allocation summary row."""

    cost_centre_id: uuid.UUID
    cost_centre_code: str
    cost_centre_name: str
    category_name: str
    total_debit: str
    total_credit: str
    net_amount: str
    net_direction: Literal["DEBIT", "CREDIT"]
    entry_count: int


class CostCentreReportResponse(BaseModel):
    """Cost Centre report."""

    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    from_date: date
    to_date: date
    currency_code: str
    rows: list[CostCentreReportRowResponse]
    total_debit: str
    total_credit: str


class ExecutiveKpiMetricResponse(BaseModel):
    """Real financial KPI value with optional prior-FY comparison."""

    key: str
    label: str
    value: str
    previous_value: str | None = None
    change_pct: str | None = None
    unit: Literal["CURRENCY", "PERCENT", "RATIO", "COUNT"] = "CURRENCY"


class ExecutiveMonthlyPointResponse(BaseModel):
    """Monthly aggregated financial series point derived from posted GL entries."""

    month: str
    label: str
    revenue: str
    expenses: str
    gross_profit: str
    net_profit: str
    cash_inflow: str
    cash_outflow: str
    cash_balance: str
    working_capital: str


class ExecutiveBreakdownItemResponse(BaseModel):
    """Named composition, concentration, or budget vs actual breakdown row."""

    id: str | None = None
    name: str
    code: str | None = None
    amount: str
    secondary_amount: str | None = None
    share_pct: str | None = None


class ExecutiveAgeingBucketResponse(BaseModel):
    """Bucketed ageing summary point."""

    bucket: str
    receivables: str
    payables: str


class ExecutiveRatiosResponse(BaseModel):
    """Computed financial ratios; null whenever denominator is zero or unavailable."""

    current_ratio: str | None = None
    quick_ratio: str | None = None
    debt_to_equity: str | None = None
    gross_margin_pct: str | None = None
    net_margin_pct: str | None = None
    working_capital: str


class ExecutiveWarningResponse(BaseModel):
    """Deterministic control exception or financial warning."""

    severity: Literal["info", "warning", "critical"]
    code: str
    title: str
    detail: str
    href: str


class ExecutiveRecentVoucherResponse(BaseModel):
    """Compact voucher summary row for operational queue."""

    id: uuid.UUID
    voucher_type: str
    voucher_number: str | None
    status: str
    voucher_date: date
    total_debit: str
    narration: str | None


class ExecutiveOperationalSummaryResponse(BaseModel):
    """Real-time accounting, banking, GST, and period-close queue counters."""

    today_vouchers_count: int
    pending_approvals_count: int
    unposted_vouchers_count: int
    unreconciled_bank_lines_count: int
    unclassified_bank_lines_count: int
    suspense_debit: str
    suspense_credit: str
    suspense_balance: str
    suspense_items_count: int
    overdue_receivables_count: int
    overdue_payables_count: int
    gst_exceptions_count: int
    fy_status: str
    recent_vouchers: list[ExecutiveRecentVoucherResponse]


class ExecutiveSummaryResponse(BaseModel):
    """Comprehensive real-data financial intelligence payload for CFO, Accountant, and Board dashboards."""

    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    financial_year_label: str
    comparative_fy_label: str | None
    as_of_date: date
    currency_code: str
    kpis: list[ExecutiveKpiMetricResponse]
    monthly_series: list[ExecutiveMonthlyPointResponse]
    revenue_composition: list[ExecutiveBreakdownItemResponse]
    expense_composition: list[ExecutiveBreakdownItemResponse]
    ageing_comparison: list[ExecutiveAgeingBucketResponse]
    customer_concentration: list[ExecutiveBreakdownItemResponse]
    supplier_concentration: list[ExecutiveBreakdownItemResponse]
    budget_vs_actual: list[ExecutiveBreakdownItemResponse]
    ratios: ExecutiveRatiosResponse
    operational: ExecutiveOperationalSummaryResponse
    warnings: list[ExecutiveWarningResponse]


class SuspenseItemResponse(BaseModel):
    """Individual suspense GL entry or unclassified bank statement item."""

    id: str
    source_type: Literal["GL_ENTRY", "BANK_STATEMENT_LINE"]
    txn_date: date
    reference: str | None
    description: str
    ledger_id: uuid.UUID | None = None
    ledger_name: str | None = None
    debit_amount: str
    credit_amount: str
    age_days: int
    status: str
    suggested_action: str


class SuspenseWorkbenchResponse(BaseModel):
    """Real-time suspense ledger & bank exception clearance workbench summary."""

    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    currency_code: str
    total_debit: str
    total_credit: str
    net_balance: str
    unresolved_count: int
    ageing_buckets: list[ExecutiveBreakdownItemResponse]
    movement_series: list[ExecutiveBreakdownItemResponse]
    items: list[SuspenseItemResponse]
