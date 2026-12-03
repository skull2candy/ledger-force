"""Pydantic v2 schemas for Vouchers, Journal Entries, and Trial Balance."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field, field_validator, model_validator

VoucherType = Literal[
    "JOURNAL",
    "CONTRA",
    "PAYMENT",
    "RECEIPT",
    "SALES",
    "PURCHASE",
    "DEBIT_NOTE",
    "CREDIT_NOTE",
]

VoucherStatus = Literal["DRAFT", "VALIDATED", "APPROVED", "POSTED", "REVERSED"]


class VoucherLineInput(BaseModel):
    """Single debit or credit posting line."""

    ledger_id: uuid.UUID
    cost_centre_id: uuid.UUID | None = None
    debit_amount: Decimal = Field(
        default=Decimal("0.0000"),
        ge=Decimal("0"),
        max_digits=18,
        decimal_places=4,
    )
    credit_amount: Decimal = Field(
        default=Decimal("0.0000"),
        ge=Decimal("0"),
        max_digits=18,
        decimal_places=4,
    )
    line_narration: str | None = Field(default=None, max_length=500)
    party_reference: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def validate_exclusive_nonzero_side(self) -> "VoucherLineInput":
        has_debit = self.debit_amount > Decimal("0")
        has_credit = self.credit_amount > Decimal("0")
        if has_debit and has_credit:
            raise ValueError("A voucher line cannot contain both debit and credit amounts.")
        if not has_debit and not has_credit:
            raise ValueError("A voucher line must have either a positive debit or credit amount.")
        return self


class VoucherCreateRequest(BaseModel):
    """Create a draft voucher with at least 2 valid posting lines."""

    financial_year_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    voucher_type: VoucherType
    voucher_date: date
    posting_date: date | None = None
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    exchange_rate: Decimal = Field(
        default=Decimal("1.000000"),
        gt=Decimal("0"),
        max_digits=18,
        decimal_places=6,
    )
    reference_number: str | None = Field(default=None, max_length=80)
    reference_date: date | None = None
    narration: str | None = Field(default=None, max_length=2000)
    lines: list[VoucherLineInput] = Field(min_length=2)

    @field_validator("currency_code")
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        return value.strip().upper()


class VoucherUpdateRequest(BaseModel):
    """Edit an unposted voucher."""

    branch_id: uuid.UUID | None = None
    voucher_type: VoucherType | None = None
    voucher_date: date | None = None
    posting_date: date | None = None
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    exchange_rate: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        max_digits=18,
        decimal_places=6,
    )
    reference_number: str | None = Field(default=None, max_length=80)
    reference_date: date | None = None
    narration: str | None = Field(default=None, max_length=2000)
    lines: list[VoucherLineInput] | None = Field(default=None, min_length=2)

    @field_validator("currency_code")
    @classmethod
    def uppercase_currency(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None


class VoucherPostRequest(BaseModel):
    """Optional body for voucher posting."""

    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


class VoucherReverseRequest(BaseModel):
    """Controlled reversal request requiring a documented audit reason."""

    reason: str = Field(min_length=3, max_length=1000)
    reversal_date: date | None = None
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


class VoucherLineResponse(BaseModel):
    """Serialized voucher line."""

    id: uuid.UUID
    line_number: int
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    ledger_type: str
    classification: str
    cost_centre_id: uuid.UUID | None
    cost_centre_name: str | None
    debit_amount: str
    credit_amount: str
    base_debit_amount: str
    base_credit_amount: str
    line_narration: str | None
    party_reference: str | None


class JournalEntryResponse(BaseModel):
    """Serialized immutable General Ledger entry."""

    id: uuid.UUID
    posting_batch_id: uuid.UUID
    voucher_id: uuid.UUID
    voucher_line_id: uuid.UUID
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    cost_centre_id: uuid.UUID | None
    entry_date: date
    voucher_type: VoucherType
    voucher_number: str
    currency_code: str
    debit_amount: str
    credit_amount: str
    base_debit_amount: str
    base_credit_amount: str
    is_reversal: bool
    created_at: datetime


class VoucherResponse(BaseModel):
    """Serialized voucher header, lines, and posted journal entries."""

    id: uuid.UUID
    organization_id: uuid.UUID
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    branch_id: uuid.UUID | None = None
    voucher_type: VoucherType
    voucher_number: str | None
    status: VoucherStatus
    voucher_date: date
    posting_date: date
    currency_code: str
    exchange_rate: str
    reference_number: str | None
    reference_date: date | None
    narration: str | None
    total_debit: str
    total_credit: str
    is_balanced: bool
    is_reversal: bool
    reversed_voucher_id: uuid.UUID | None
    reversal_voucher_id: uuid.UUID | None
    reversal_reason: str | None
    validated_at: datetime | None
    approved_at: datetime | None
    posted_at: datetime | None
    reversed_at: datetime | None
    version: int
    lines: list[VoucherLineResponse]
    journal_entries: list[JournalEntryResponse]
    created_at: datetime
    updated_at: datetime


VoucherSummaryResponse = VoucherResponse


class VoucherPageResponse(BaseModel):
    """Paginated voucher listing."""

    items: list[VoucherResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class TrialBalanceRowResponse(BaseModel):
    """Trial balance row per ledger."""

    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    account_group_name: str
    classification: str
    opening_debit: str
    opening_credit: str
    period_debit: str
    period_credit: str
    closing_debit: str
    closing_credit: str


class TrialBalanceResponse(BaseModel):
    """Complete trial balance summary proving Total Debits == Total Credits."""

    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    financial_year_label: str
    currency_code: str
    rows: list[TrialBalanceRowResponse]
    total_opening_debit: str
    total_opening_credit: str
    total_period_debit: str
    total_period_credit: str
    total_closing_debit: str
    total_closing_credit: str
    is_balanced: bool
