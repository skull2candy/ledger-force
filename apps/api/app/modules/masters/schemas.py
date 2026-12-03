"""Pydantic v2 schemas for Accounting Masters."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

AccountClassification = Literal["ASSET", "LIABILITY", "EQUITY", "INCOME", "EXPENSE"]
BalanceDirection = Literal["DEBIT", "CREDIT"]
LedgerType = Literal[
    "GENERAL",
    "CASH",
    "BANK",
    "DEBTOR",
    "CREDITOR",
    "TAX",
    "EXPENSE",
    "INCOME",
    "ASSET",
    "LIABILITY",
    "EQUITY",
]
LedgerStatus = Literal["ACTIVE", "INACTIVE", "ARCHIVED"]

CLASSIFICATION_TO_NATURE: dict[str, str] = {
    "ASSET": "DEBIT",
    "EXPENSE": "DEBIT",
    "LIABILITY": "CREDIT",
    "EQUITY": "CREDIT",
    "INCOME": "CREDIT",
}

ALLOWED_LEDGER_TYPES_BY_CLASSIFICATION: dict[str, frozenset[str]] = {
    "ASSET": frozenset({"GENERAL", "CASH", "BANK", "DEBTOR", "ASSET", "TAX"}),
    "LIABILITY": frozenset({"GENERAL", "CREDITOR", "LIABILITY", "TAX"}),
    "EQUITY": frozenset({"GENERAL", "EQUITY"}),
    "INCOME": frozenset({"GENERAL", "INCOME"}),
    "EXPENSE": frozenset({"GENERAL", "EXPENSE"}),
}


class AccountGroupCreateRequest(BaseModel):
    """Create a primary account group or subgroup under an existing parent group."""

    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)
    parent_id: uuid.UUID | None = None
    classification: AccountClassification
    affects_gross_profit: bool = False
    sort_order: int = Field(default=100, ge=0, le=10000)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().upper()


class AccountGroupUpdateRequest(BaseModel):
    """Controlled update for an account group."""

    name: str | None = Field(default=None, min_length=2, max_length=160)
    affects_gross_profit: bool | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10000)


class AccountGroupResponse(BaseModel):
    """Account group representation."""

    id: uuid.UUID
    organization_id: uuid.UUID
    company_id: uuid.UUID
    parent_id: uuid.UUID | None
    code: str
    name: str
    classification: AccountClassification
    nature: BalanceDirection
    affects_gross_profit: bool
    is_system: bool
    is_active: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime


class OpeningBalanceInput(BaseModel):
    """Opening balance specification for a financial year."""

    financial_year_id: uuid.UUID | None = None
    amount: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), max_digits=18, decimal_places=4)
    direction: BalanceDirection


class LedgerCreateRequest(BaseModel):
    """Create a company-specific ledger with optional opening balance."""

    account_group_id: uuid.UUID
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=200)
    ledger_type: LedgerType = "GENERAL"
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    allow_cost_centre: bool = False
    maintain_bill_by_bill: bool = False
    credit_limit: Decimal | None = Field(default=None, ge=Decimal("0"), max_digits=18, decimal_places=4)
    credit_days: int | None = Field(default=None, ge=0, le=3650)
    tax_registration_id: str | None = Field(default=None, max_length=32)
    pan: str | None = Field(default=None, max_length=16)
    bank_account_number: str | None = Field(default=None, max_length=64)
    bank_ifsc: str | None = Field(default=None, max_length=24)
    bank_name: str | None = Field(default=None, max_length=120)
    tax_category: str | None = Field(default=None, max_length=32)
    tax_rate: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("100"),
        max_digits=7,
        decimal_places=4,
    )
    notes: str | None = Field(default=None, max_length=2000)
    opening_balance: OpeningBalanceInput | None = None

    @field_validator("code", "currency_code")
    @classmethod
    def uppercase_fields(cls, value: str) -> str:
        return value.strip().upper()


class LedgerUpdateRequest(BaseModel):
    """Controlled edit payload for a ledger master."""

    account_group_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=200)
    ledger_type: LedgerType | None = None
    allow_cost_centre: bool | None = None
    maintain_bill_by_bill: bool | None = None
    credit_limit: Decimal | None = Field(default=None, ge=Decimal("0"), max_digits=18, decimal_places=4)
    credit_days: int | None = Field(default=None, ge=0, le=3650)
    tax_registration_id: str | None = Field(default=None, max_length=32)
    pan: str | None = Field(default=None, max_length=16)
    bank_account_number: str | None = Field(default=None, max_length=64)
    bank_ifsc: str | None = Field(default=None, max_length=24)
    bank_name: str | None = Field(default=None, max_length=120)
    tax_category: str | None = Field(default=None, max_length=32)
    tax_rate: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("100"),
        max_digits=7,
        decimal_places=4,
    )
    notes: str | None = Field(default=None, max_length=2000)
    opening_balance: OpeningBalanceInput | None = None


class LedgerStatusRequest(BaseModel):
    """Controlled ledger status transition."""

    status: LedgerStatus


class OpeningBalanceResponse(BaseModel):
    """Serialized ledger opening balance."""

    id: uuid.UUID
    financial_year_id: uuid.UUID
    ledger_id: uuid.UUID
    amount: str
    direction: BalanceDirection
    source: str
    migrated_from_fy_id: uuid.UUID | None
    effective_date: date


class LedgerResponse(BaseModel):
    """Serialized ledger master with group info and active FY opening balance."""

    id: uuid.UUID
    organization_id: uuid.UUID
    company_id: uuid.UUID
    account_group_id: uuid.UUID
    account_group_code: str
    account_group_name: str
    classification: AccountClassification
    code: str
    name: str
    ledger_type: LedgerType
    status: LedgerStatus
    is_active: bool
    currency_code: str
    allow_cost_centre: bool
    maintain_bill_by_bill: bool
    credit_limit: str | None
    credit_days: int | None
    tax_registration_id: str | None
    pan: str | None
    bank_account_number: str | None
    bank_ifsc: str | None
    bank_name: str | None
    tax_category: str | None
    tax_rate: str | None
    notes: str | None
    version: int
    opening_balance: OpeningBalanceResponse | None
    created_at: datetime
    updated_at: datetime


class OpeningBalanceTotalsResponse(BaseModel):
    """Exact Decimal summary of opening balances across all company ledgers for a FY."""

    financial_year_id: uuid.UUID | None
    total_debit: str
    total_credit: str
    difference: str
    is_balanced: bool


class LedgerPageResponse(BaseModel):
    """Paginated ledger query response."""

    items: list[LedgerResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    summary: OpeningBalanceTotalsResponse


class LedgerImportRowInput(BaseModel):
    """Single ledger row for structured JSON import."""

    code: str
    name: str
    account_group_code: str
    ledger_type: str = "GENERAL"
    currency_code: str = "INR"
    allow_cost_centre: bool = False
    maintain_bill_by_bill: bool = False
    tax_registration_id: str | None = None
    pan: str | None = None
    opening_amount: str = "0"
    opening_direction: str | None = None


class LedgerImportRequest(BaseModel):
    """Import ledgers from CSV text or structured rows with dry-run validation."""

    financial_year_id: uuid.UUID | None = None
    dry_run: bool = True
    csv_content: str | None = None
    rows: list[LedgerImportRowInput] | None = None

    @model_validator(mode="after")
    def require_payload(self) -> "LedgerImportRequest":
        if not self.csv_content and not self.rows:
            raise ValueError("Either csv_content or rows must be provided.")
        return self


class LedgerImportRowResult(BaseModel):
    """Per-row validation outcome."""

    row_number: int
    code: str
    name: str
    status: Literal["valid", "error"]
    errors: list[str]


class LedgerImportResponse(BaseModel):
    """Import validation or commit summary."""

    dry_run: bool
    total_rows: int
    valid_rows: int
    error_rows: int
    imported_count: int
    results: list[LedgerImportRowResult]


class OpeningBalanceMigrationRequest(BaseModel):
    """Carry forward opening balances from source financial year to target financial year."""

    source_financial_year_id: uuid.UUID
    overwrite_existing: bool = False


class OpeningBalanceMigrationResponse(BaseModel):
    """Opening balance migration summary."""

    source_financial_year_id: uuid.UUID
    target_financial_year_id: uuid.UUID
    migrated_count: int
    skipped_count: int


class CostCategoryCreateRequest(BaseModel):
    """Create a cost category."""

    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    allocate_revenue: bool = True
    allocate_non_revenue: bool = False

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().upper()


class CostCategoryResponse(BaseModel):
    """Cost category summary."""

    id: uuid.UUID
    organization_id: uuid.UUID
    company_id: uuid.UUID
    code: str
    name: str
    allocate_revenue: bool
    allocate_non_revenue: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CostCentreCreateRequest(BaseModel):
    """Create a hierarchical cost centre under a cost category."""

    category_id: uuid.UUID
    parent_id: uuid.UUID | None = None
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().upper()


class CostCentreUpdateRequest(BaseModel):
    """Controlled update for a cost centre."""

    name: str | None = Field(default=None, min_length=2, max_length=160)
    is_active: bool | None = None


class CostCentreResponse(BaseModel):
    """Cost centre summary."""

    id: uuid.UUID
    organization_id: uuid.UUID
    company_id: uuid.UUID
    category_id: uuid.UUID
    category_name: str
    parent_id: uuid.UUID | None
    code: str
    name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
