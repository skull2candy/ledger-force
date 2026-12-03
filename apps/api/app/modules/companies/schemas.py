"""Pydantic schemas for companies, context switching, and financial years."""

from datetime import date, datetime
from typing import Literal
import uuid

from pydantic import BaseModel, Field, field_validator, model_validator


class CompanyCreateRequest(BaseModel):
    """Create a new company within the active organization."""

    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    legal_name: str | None = Field(default=None, max_length=240)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    base_currency: str = Field(default="INR", min_length=3, max_length=3)
    timezone: str = Field(default="Asia/Kolkata", min_length=2, max_length=64)
    accounting_method: Literal["ACCRUAL", "CASH"] = "ACCRUAL"
    books_beginning_from: date
    tax_registration_id: str | None = Field(default=None, max_length=32)
    pan: str | None = Field(default=None, max_length=16)
    state_code: str | None = Field(default=None, max_length=8)

    @field_validator("code", "country_code", "base_currency")
    @classmethod
    def uppercase_codes(cls, value: str) -> str:
        return value.strip().upper()


class CompanyResponse(BaseModel):
    """Company representation scoped to an organization."""

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    code: str
    legal_name: str | None
    country_code: str
    base_currency: str
    timezone: str
    accounting_method: str
    books_beginning_from: date
    tax_registration_id: str | None
    pan: str | None
    state_code: str | None
    is_active: bool
    role: str
    created_at: datetime


class ContextSwitchRequest(BaseModel):
    """Switch active organization, company, and/or financial year in the current session."""

    organization_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    financial_year_id: uuid.UUID | None = None


class FinancialYearCreateRequest(BaseModel):
    """Create a financial year for a company."""

    label: str = Field(min_length=3, max_length=40)
    start_date: date
    end_date: date
    is_default: bool = False

    @model_validator(mode="after")
    def validate_dates(self) -> "FinancialYearCreateRequest":
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be strictly after start_date.")
        return self


class FinancialYearStatusRequest(BaseModel):
    """Transition financial year status."""

    status: Literal["OPEN", "LOCKED", "CLOSED"]
    reason: str | None = Field(default=None, max_length=500)


class FinancialYearReopenRequest(BaseModel):
    """Explicitly reopen a locked or closed financial year with an audited reason."""

    status: Literal["OPEN", "LOCKED"] = "OPEN"
    reason: str = Field(min_length=5, max_length=500)


class FinancialYearResponse(BaseModel):
    """Financial year summary."""

    id: uuid.UUID
    organization_id: uuid.UUID
    company_id: uuid.UUID
    label: str
    start_date: date
    end_date: date
    status: str
    is_default: bool
    closed_at: datetime | None
    created_at: datetime


class BranchCreateRequest(BaseModel):
    """Create a company branch."""

    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)
    state_code: str | None = Field(default=None, max_length=8)
    is_head_office: bool = False

    @field_validator("code")
    @classmethod
    def uppercase_code(cls, value: str) -> str:
        return value.strip().upper()


class BranchResponse(BaseModel):
    """Branch summary."""

    id: uuid.UUID
    organization_id: uuid.UUID
    company_id: uuid.UUID
    code: str
    name: str
    state_code: str | None
    is_head_office: bool
    is_active: bool
