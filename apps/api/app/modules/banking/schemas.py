"""Pydantic v2 schemas for Banking, Cheque Tracking, Statement Import, Reconciliation & Cash Flow."""

import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

BankAccountType = Literal["CURRENT", "SAVINGS", "OD_CC", "ESCROW"]
PaymentMode = Literal[
    "CHEQUE", "NEFT", "RTGS", "IMPS", "UPI", "ACH", "CARD", "CASH", "BANK_CHARGES", "INTEREST", "OTHER"
]
ChequeLeafStatus = Literal["AVAILABLE", "ISSUED", "CLEARED", "BOUNCED", "CANCELLED", "VOID"]
StatementFileFormat = Literal["CSV", "TSV", "XLSX"]
StatementDirection = Literal["CR", "DR"]
StatementMatchStatus = Literal["UNMATCHED", "PARTIALLY_MATCHED", "MATCHED", "EXCEPTION", "DUPLICATE_SKIPPED"]
MatchKind = Literal["MANUAL", "SUGGESTED_ACCEPTED", "PARTIAL", "EXPLICIT_AUTHORIZED_POST"]

_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


class BankImportMappingCreateRequest(BaseModel):
    mapping_name: str = Field(min_length=2, max_length=80)
    file_format: StatementFileFormat = "CSV"
    header_row_index: int = Field(default=1, ge=1, le=50)
    date_column: str = Field(min_length=1, max_length=80)
    date_format: str = Field(default="%Y-%m-%d", min_length=2, max_length=32)
    description_column: str = Field(min_length=1, max_length=80)
    reference_column: str | None = Field(default=None, max_length=80)
    debit_column: str | None = Field(default=None, max_length=80)
    credit_column: str | None = Field(default=None, max_length=80)
    amount_column: str | None = Field(default=None, max_length=80)
    dr_cr_column: str | None = Field(default=None, max_length=80)
    balance_column: str | None = Field(default=None, max_length=80)
    value_date_column: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def validate_amount_columns(self) -> "BankImportMappingCreateRequest":
        has_split = bool(self.debit_column and self.credit_column)
        has_single = bool(self.amount_column and self.dr_cr_column)
        if not (has_split or has_single):
            raise ValueError("Configure either (debit_column + credit_column) or (amount_column + dr_cr_column).")
        return self


class BankImportMappingResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    mapping_name: str
    file_format: StatementFileFormat
    header_row_index: int
    date_column: str
    date_format: str
    description_column: str
    reference_column: str | None
    debit_column: str | None
    credit_column: str | None
    amount_column: str | None
    dr_cr_column: str | None
    balance_column: str | None
    value_date_column: str | None
    is_active: bool


class BankAccountCreateRequest(BaseModel):
    ledger_id: uuid.UUID
    account_name: str = Field(min_length=2, max_length=120)
    bank_name: str = Field(min_length=2, max_length=120)
    branch_name: str | None = Field(default=None, max_length=120)
    account_type: BankAccountType = "CURRENT"
    account_number: str = Field(min_length=6, max_length=34)
    ifsc_code: str | None = Field(default=None, max_length=11)
    swift_code: str | None = Field(default=None, max_length=11)
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    overdraft_limit: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    default_import_mapping_id: uuid.UUID | None = None

    @field_validator("account_number")
    @classmethod
    def clean_acct_no(cls, v: str) -> str:
        clean = "".join(ch for ch in v.strip() if ch.isalnum())
        if len(clean) < 6:
            raise ValueError("Bank account number must contain at least 6 alphanumeric characters.")
        return clean

    @field_validator("ifsc_code")
    @classmethod
    def validate_ifsc(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        clean = v.strip().upper()
        if not _IFSC_RE.match(clean):
            raise ValueError("IFSC must match 11-character Indian IFSC pattern (e.g. HDFC0001234).")
        return clean

    @field_validator("currency_code")
    @classmethod
    def upper_curr(cls, v: str) -> str:
        return v.strip().upper()


class BankAccountResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    account_name: str
    bank_name: str
    branch_name: str | None
    account_type: BankAccountType
    account_number_masked: str
    ifsc_code: str | None
    swift_code: str | None
    currency_code: str
    overdraft_limit: str
    default_import_mapping_id: uuid.UUID | None
    book_balance: str
    is_active: bool


class BankAccountRevealResponse(BaseModel):
    bank_account_id: uuid.UUID
    account_number: str
    account_number_masked: str
    warning: str


class ChequeBookCreateRequest(BaseModel):
    book_name: str = Field(min_length=2, max_length=80)
    series_prefix: str = Field(default="", max_length=16)
    start_number: int = Field(ge=1)
    end_number: int = Field(ge=1)
    padding: int = Field(default=6, ge=4, le=10)

    @model_validator(mode="after")
    def validate_range(self) -> "ChequeBookCreateRequest":
        if self.end_number < self.start_number:
            raise ValueError("end_number must be >= start_number.")
        if (self.end_number - self.start_number + 1) > 500:
            raise ValueError("Maximum 500 cheque leaves allowed per cheque book batch.")
        return self


class ChequeBookResponse(BaseModel):
    id: uuid.UUID
    bank_account_id: uuid.UUID
    book_name: str
    series_prefix: str
    start_number: int
    end_number: int
    next_number: int
    padding: int
    available_count: int
    issued_count: int
    cleared_count: int
    is_active: bool


class ChequeLeafResponse(BaseModel):
    id: uuid.UUID
    cheque_book_id: uuid.UUID
    bank_account_id: uuid.UUID
    cheque_number: str
    status: ChequeLeafStatus
    voucher_id: uuid.UUID | None
    payee_name: str | None
    issue_date: date | None
    amount: str | None
    clearing_date: date | None
    remarks: str | None


class ChequeStatusUpdateRequest(BaseModel):
    status: Literal["BOUNCED", "CANCELLED", "VOID"]
    remarks: str | None = Field(default=None, max_length=255)


class BankingVoucherCreateRequest(BaseModel):
    """Create and post a Cash or Bank Payment / Receipt / Contra voucher with cheque/UTR tracking."""

    financial_year_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    voucher_type: Literal["PAYMENT", "RECEIPT", "CONTRA"]
    voucher_date: date
    bank_or_cash_ledger_id: uuid.UUID
    contra_ledger_id: uuid.UUID
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=4)
    payment_mode: PaymentMode = "NEFT"
    instrument_number: str | None = Field(default=None, max_length=64)
    instrument_date: date | None = None
    utr_reference: str | None = Field(default=None, max_length=64)
    cheque_leaf_id: uuid.UUID | None = None
    counterparty_name: str | None = Field(default=None, max_length=160)
    cost_centre_id: uuid.UUID | None = None
    narration: str = Field(min_length=2, max_length=500)
    post_immediately: bool = True


class BankBookTransactionRow(BaseModel):
    journal_entry_id: uuid.UUID
    voucher_id: uuid.UUID
    voucher_number: str | None
    voucher_type: str
    posting_date: date
    direction: Literal["DEBIT", "CREDIT"]  # DEBIT = money in / deposit, CREDIT = money out / payment
    amount: str
    reconciled_amount: str
    remaining_amount: str
    payment_mode: str | None
    instrument_number: str | None
    utr_reference: str | None
    counterparty_name: str | None
    narration: str | None


class BankStatementLineResponse(BaseModel):
    id: uuid.UUID
    import_id: uuid.UUID
    bank_account_id: uuid.UUID
    row_number: int
    txn_date: date
    value_date: date | None
    direction: StatementDirection
    amount: str
    balance_after: str | None
    description: str
    reference_number: str | None
    is_duplicate: bool
    reconciled_amount: str
    remaining_amount: str
    match_status: StatementMatchStatus
    exception_reason: str | None
    variance_amount: str
    reconciled_at: datetime | None


class BankStatementImportResponse(BaseModel):
    id: uuid.UUID
    bank_account_id: uuid.UUID
    mapping_id: uuid.UUID | None
    file_name: str
    file_format: StatementFileFormat
    total_rows: int
    imported_rows: int
    duplicate_rows: int
    statement_closing_balance: str | None
    created_at: datetime
    lines: list[BankStatementLineResponse]


class MatchCandidateSuggestion(BaseModel):
    journal_entry_id: uuid.UUID
    voucher_id: uuid.UUID
    voucher_number: str | None
    voucher_type: str
    posting_date: date
    amount: str
    remaining_amount: str
    payment_mode: str | None
    instrument_number: str | None
    utr_reference: str | None
    narration: str | None
    confidence_score: int
    match_reasons: list[str]


class MatchAllocationInput(BaseModel):
    journal_entry_id: uuid.UUID
    matched_amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=4)


class ReconcileStatementRequest(BaseModel):
    """Explicit manual/suggested/partial/many-to-one reconciliation allocations."""

    statement_line_id: uuid.UUID
    match_kind: Literal["MANUAL", "SUGGESTED_ACCEPTED", "PARTIAL"] = "MANUAL"
    allocations: list[MatchAllocationInput] = Field(min_length=1)
    notes: str | None = Field(default=None, max_length=255)


class ReconcileManyToOneRequest(BaseModel):
    """Match multiple statement lines or multiple book lines explicitly."""

    statement_line_ids: list[uuid.UUID] = Field(min_length=1)
    journal_entry_ids: list[uuid.UUID] = Field(min_length=1)
    notes: str | None = Field(default=None, max_length=255)


class MarkExceptionRequest(BaseModel):
    exception_reason: str = Field(min_length=3, max_length=300)
    variance_amount: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))


class ExplicitAuthorizedPostRequest(BaseModel):
    """Requires banking:authorize_post permission and explicit_authorization=True."""

    explicit_authorization: Literal[True]
    contra_ledger_id: uuid.UUID
    voucher_type: Literal["PAYMENT", "RECEIPT"]
    payment_mode: PaymentMode = "OTHER"
    narration: str = Field(min_length=3, max_length=500)
    authorization_note: str = Field(min_length=5, max_length=300)


class UnmatchRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


class BankReconciliationStatementResponse(BaseModel):
    bank_account_id: uuid.UUID
    account_name: str
    account_number_masked: str
    as_of_date: date
    book_balance_as_of_date: str
    unpresented_cheques_and_payments: list[BankBookTransactionRow]
    unpresented_payments_total: str
    deposits_in_transit: list[BankBookTransactionRow]
    deposits_in_transit_total: str
    reconciled_book_balance: str
    unmatched_statement_credits: list[BankStatementLineResponse]
    unmatched_statement_credits_total: str
    unmatched_statement_debits: list[BankStatementLineResponse]
    unmatched_statement_debits_total: str
    exception_lines_count: int
    latest_statement_balance: str | None
    reconciliation_difference: str | None
    is_reconciled: bool


class LiquidityAccountRow(BaseModel):
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    ledger_type: str
    opening_balance: str
    inflows: str
    outflows: str
    closing_book_balance: str
    uncleared_deposits: str
    uncleared_payments: str
    estimated_available_bank_balance: str


class CashFlowAnalysisResponse(BaseModel):
    company_id: uuid.UUID
    from_date: date
    to_date: date
    total_opening_liquidity: str
    total_inflows: str
    total_outflows: str
    net_cash_flow: str
    total_closing_book_liquidity: str
    accounts: list[LiquidityAccountRow]
    by_payment_mode: dict[str, str]
