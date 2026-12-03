"""Pydantic v2 schemas for configurable Indian TDS & TCS Masters, Rules, Challans & Returns."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.tds.validators import validate_bsr_code, validate_pan, validate_tan

TdsTaxType = Literal["TDS", "TCS"]
TdsDeductorCategory = Literal[
    "COMPANY", "PARTNERSHIP_FIRM", "INDIVIDUAL_HUF", "GOVERNMENT", "LOCAL_AUTHORITY", "AOP_BOI", "TRUST"
]
TdsPartyRole = Literal["DEDUCTEE", "COLLECTEE", "BOTH"]
TdsDeducteeType = Literal["COMPANY", "INDIVIDUAL_HUF", "PARTNERSHIP_LLP", "GOVT_BODY", "NON_RESIDENT", "OTHER"]
TdsRuleDeducteeType = Literal[
    "COMPANY", "INDIVIDUAL_HUF", "PARTNERSHIP_LLP", "GOVT_BODY", "NON_RESIDENT", "OTHER", "ALL"
]
TdsPanStatus = Literal["VALID_FORMAT", "NO_PAN_OR_INVALID", "INOPERATIVE_PAN", "USER_VERIFIED"]
TdsReturnForm = Literal["26Q", "27Q", "27EQ", "24Q", "OTHER"]
TdsThresholdMode = Literal["NONE", "SINGLE_OR_CUMULATIVE_WHOLE", "CUMULATIVE_EXCESS_ONLY"]
TdsPostingMode = Literal["DEDUCT_WITH_EXPENSE", "RECLASSIFY_FROM_PARTY", "WITHHOLDING_ONLY"]
TdsQuarter = Literal["Q1", "Q2", "Q3", "Q4"]


class TdsSettingsUpsertRequest(BaseModel):
    tan: str | None = None
    pan: str | None = None
    deductor_category: TdsDeductorCategory = "COMPANY"
    responsible_person_name: str | None = Field(default=None, max_length=120)
    responsible_person_designation: str | None = Field(default=None, max_length=80)
    responsible_person_pan: str | None = None
    responsible_person_email: str | None = Field(default=None, max_length=160)
    responsible_person_phone: str | None = Field(default=None, max_length=20)
    state_code: str | None = Field(default=None, max_length=2)
    default_tds_payable_ledger_id: uuid.UUID | None = None
    default_tcs_payable_ledger_id: uuid.UUID | None = None
    default_interest_late_fee_ledger_id: uuid.UUID | None = None
    verification_status: Literal["UNVERIFIED_USER_CONFIGURED", "VERIFIED_BY_PRACTITIONER"] = (
        "UNVERIFIED_USER_CONFIGURED"
    )
    verified_by_note: str | None = None

    @model_validator(mode="after")
    def validate_identifiers(self) -> "TdsSettingsUpsertRequest":
        if self.tan and self.tan.strip():
            self.tan = validate_tan(self.tan)
        else:
            self.tan = None
        if self.pan and self.pan.strip():
            self.pan = validate_pan(self.pan)
        else:
            self.pan = None
        if self.responsible_person_pan and self.responsible_person_pan.strip():
            self.responsible_person_pan = validate_pan(self.responsible_person_pan)
        else:
            self.responsible_person_pan = None
        return self


class TdsSettingsResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    tan: str | None
    pan: str | None
    deductor_category: TdsDeductorCategory
    responsible_person_name: str | None
    responsible_person_designation: str | None
    responsible_person_pan: str | None
    responsible_person_email: str | None
    responsible_person_phone: str | None
    state_code: str | None
    default_tds_payable_ledger_id: uuid.UUID | None
    default_tcs_payable_ledger_id: uuid.UUID | None
    default_interest_late_fee_ledger_id: uuid.UUID | None
    verification_status: str
    verified_by_note: str | None


class TdsPartyCreateRequest(BaseModel):
    ledger_id: uuid.UUID
    party_role: TdsPartyRole = "DEDUCTEE"
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    legal_name: str = Field(min_length=2, max_length=200)
    deductee_type: TdsDeducteeType = "COMPANY"
    residential_status: Literal["RESIDENT", "NON_RESIDENT"] = "RESIDENT"
    pan: str | None = None
    pan_status: TdsPanStatus | None = None
    pan_aadhaar_linked: bool | None = None
    lower_deduction_cert_no: str | None = Field(default=None, max_length=64)
    lower_deduction_rate: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    lower_cert_valid_from: date | None = None
    lower_cert_valid_to: date | None = None
    lower_cert_limit: Decimal | None = Field(default=None, gt=Decimal("0"))
    email: str | None = None
    address: str | None = None

    @field_validator("code")
    @classmethod
    def upper_code(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def validate_pan_and_cert(self) -> "TdsPartyCreateRequest":
        if self.pan and self.pan.strip():
            self.pan = validate_pan(self.pan)
            if self.pan_status is None:
                self.pan_status = "VALID_FORMAT"
        else:
            self.pan = None
            if self.pan_status is None or self.pan_status in ("VALID_FORMAT", "USER_VERIFIED"):
                self.pan_status = "NO_PAN_OR_INVALID"

        if self.lower_deduction_cert_no:
            if self.lower_deduction_rate is None:
                raise ValueError("lower_deduction_rate is required when lower_deduction_cert_no is set.")
            if (
                self.lower_cert_valid_from is not None
                and self.lower_cert_valid_to is not None
                and self.lower_cert_valid_to < self.lower_cert_valid_from
            ):
                raise ValueError("lower_cert_valid_to must be on or after lower_cert_valid_from.")
        return self


class TdsPartyResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    party_role: TdsPartyRole
    code: str
    legal_name: str
    deductee_type: TdsDeducteeType
    residential_status: str
    pan: str | None
    pan_status: TdsPanStatus
    pan_aadhaar_linked: bool | None
    lower_deduction_cert_no: str | None
    lower_deduction_rate: str | None
    lower_cert_valid_from: date | None
    lower_cert_valid_to: date | None
    lower_cert_limit: str | None
    is_active: bool


class TdsSectionRuleCreateRequest(BaseModel):
    tax_type: TdsTaxType
    section_code: str = Field(min_length=2, max_length=24, pattern=r"^[A-Za-z0-9()._-]+$")
    version: int = Field(default=1, ge=1)
    return_form_type: TdsReturnForm = "26Q"
    deductee_type: TdsRuleDeducteeType = "ALL"
    nature_of_payment: str = Field(min_length=2, max_length=200)
    base_rate_percent: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))
    surcharge_percent: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), le=Decimal("100"))
    health_education_cess_percent: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), le=Decimal("100"))
    higher_rate_no_pan_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    single_txn_threshold: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    cumulative_fy_threshold: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    threshold_mode: TdsThresholdMode = "NONE"
    effective_from: date
    effective_to: date | None = None
    liability_ledger_id: uuid.UUID | None = None
    official_reference: str | None = Field(default=None, max_length=200)
    verification_status: Literal["PENDING_VERIFICATION", "VERIFIED"] = "PENDING_VERIFICATION"

    @field_validator("section_code")
    @classmethod
    def upper_section(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def validate_dates(self) -> "TdsSectionRuleCreateRequest":
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("effective_to must be on or after effective_from.")
        return self


class TdsSectionRuleResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    tax_type: TdsTaxType
    section_code: str
    version: int
    return_form_type: TdsReturnForm
    deductee_type: TdsRuleDeducteeType
    nature_of_payment: str
    base_rate_percent: str
    surcharge_percent: str
    health_education_cess_percent: str
    higher_rate_no_pan_percent: str | None
    single_txn_threshold: str
    cumulative_fy_threshold: str
    threshold_mode: TdsThresholdMode
    effective_from: date
    effective_to: date | None
    liability_ledger_id: uuid.UUID | None
    official_reference: str | None
    verification_status: str
    is_active: bool


class TdsCalculatePreviewRequest(BaseModel):
    party_id: uuid.UUID
    section_rule_id: uuid.UUID
    txn_date: date
    gross_amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=4)
    override_rate_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    override_reason: str | None = Field(default=None, max_length=200)
    round_tax_to_rupee: bool = True


class TdsCalculationPreviewResponse(BaseModel):
    tax_type: TdsTaxType
    section_code: str
    rule_version: int
    verification_status: str
    official_reference: str | None
    quarter: TdsQuarter
    gross_amount: str
    ytd_prior_gross: str
    taxable_base_amount: str
    applied_rate_percent: str
    base_tax_amount: str
    surcharge_amount: str
    cess_amount: str
    total_tax: str
    net_party_amount: str
    applied_exception_type: str
    exception_notes: str | None
    warnings: list[str]


class TdsTransactionCreateRequest(BaseModel):
    financial_year_id: uuid.UUID | None = None
    party_id: uuid.UUID
    section_rule_id: uuid.UUID
    txn_date: date
    gross_amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=4)
    posting_mode: TdsPostingMode = "RECLASSIFY_FROM_PARTY"
    expense_or_income_ledger_id: uuid.UUID | None = None
    source_gst_invoice_id: uuid.UUID | None = None
    override_rate_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    override_reason: str | None = Field(default=None, max_length=200)
    round_tax_to_rupee: bool = True
    reference_number: str | None = Field(default=None, max_length=64)
    narration: str | None = Field(default=None, max_length=500)


class TdsTransactionResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    deduction_number: str
    tax_type: TdsTaxType
    section_rule_id: uuid.UUID
    section_code: str
    return_form_type: TdsReturnForm
    party_id: uuid.UUID
    party_code: str
    party_name: str
    party_pan: str | None
    txn_date: date
    quarter: TdsQuarter
    gross_amount: str
    ytd_prior_gross: str
    taxable_base_amount: str
    applied_rate_percent: str
    base_tax_amount: str
    surcharge_amount: str
    cess_amount: str
    total_tax: str
    net_party_amount: str
    deposited_amount: str
    posting_mode: TdsPostingMode
    voucher_id: uuid.UUID | None
    source_gst_invoice_id: uuid.UUID | None
    applied_exception_type: str
    exception_notes: str | None
    status: str
    reference_number: str | None
    created_at: datetime


class TdsChallanAllocationInput(BaseModel):
    tds_transaction_id: uuid.UUID
    allocated_amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=4)


class TdsChallanCreateRequest(BaseModel):
    financial_year_id: uuid.UUID | None = None
    tax_type: TdsTaxType
    section_code: str = Field(min_length=2, max_length=24)
    bsr_code: str
    challan_serial_no: str = Field(min_length=1, max_length=16)
    deposit_date: date
    minor_head_code: str = Field(default="200", min_length=3, max_length=12)
    bank_ledger_id: uuid.UUID
    liability_ledger_id: uuid.UUID | None = None
    interest_amount: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    late_fee_amount: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    penalty_amount: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    allocations: list[TdsChallanAllocationInput] = Field(min_length=1)
    pay_immediately: bool = True
    notes: str | None = None

    @field_validator("bsr_code")
    @classmethod
    def check_bsr(cls, v: str) -> str:
        return validate_bsr_code(v)

    @field_validator("section_code")
    @classmethod
    def upper_sec(cls, v: str) -> str:
        return v.strip().upper()


class TdsChallanAllocationResponse(BaseModel):
    tds_transaction_id: uuid.UUID
    deduction_number: str
    party_name: str
    allocated_amount: str


class TdsChallanResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    challan_number: str
    tax_type: TdsTaxType
    section_code: str
    quarter: TdsQuarter
    bsr_code: str
    challan_serial_no: str
    deposit_date: date
    minor_head_code: str
    tax_amount: str
    interest_amount: str
    late_fee_amount: str
    penalty_amount: str
    total_amount: str
    status: str
    voucher_id: uuid.UUID | None
    allocations: list[TdsChallanAllocationResponse]


class TdsReturnSummaryResponse(BaseModel):
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    quarter: TdsQuarter
    form_type: TdsReturnForm
    deductor_tan: str | None
    deductor_pan: str | None
    responsible_person_name: str | None
    total_gross_amount: str
    total_tax_deducted: str
    total_tax_deposited: str
    pending_deposit_amount: str
    gl_liability_balance: str
    gl_reconciled: bool
    gl_difference: str
    deductee_rows: list[dict[str, Any]]
    challan_rows: list[dict[str, Any]]
    exceptions: list[dict[str, str]]
    compliance_notice: str
