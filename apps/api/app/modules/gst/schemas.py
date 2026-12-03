"""Pydantic v2 schemas for Indian GST Masters, Tax Rules, Invoices, Returns, and Reconciliation."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.gst.validators import validate_gstin, validate_pan, validate_state_code

GstRegistrationType = Literal[
    "REGULAR",
    "COMPOSITION",
    "UNREGISTERED",
    "SEZ_WITH_PAY",
    "SEZ_WITHOUT_PAY",
    "OVERSEAS",
    "DEEMED_EXPORT",
]
GstPartyType = Literal["CUSTOMER", "SUPPLIER", "BOTH"]
GstSupplyType = Literal["GOODS", "SERVICES"]
GstPricingMode = Literal["EXCLUSIVE", "INCLUSIVE"]
GstDocumentType = Literal["SALES_INVOICE", "PURCHASE_BILL", "CREDIT_NOTE", "DEBIT_NOTE"]
GstItcEligibility = Literal["ELIGIBLE", "INELIGIBLE", "BLOCKED", "NOT_APPLICABLE"]


class GstSettingsUpsertRequest(BaseModel):
    """Configure company GSTIN, state code, default GST ledgers, and compliance verification."""

    gstin: str | None = None
    state_code: str | None = None
    registration_type: GstRegistrationType = "REGULAR"
    output_cgst_ledger_id: uuid.UUID | None = None
    output_sgst_ledger_id: uuid.UUID | None = None
    output_igst_ledger_id: uuid.UUID | None = None
    output_cess_ledger_id: uuid.UUID | None = None
    input_cgst_ledger_id: uuid.UUID | None = None
    input_sgst_ledger_id: uuid.UUID | None = None
    input_igst_ledger_id: uuid.UUID | None = None
    input_cess_ledger_id: uuid.UUID | None = None
    rcm_cgst_payable_ledger_id: uuid.UUID | None = None
    rcm_sgst_payable_ledger_id: uuid.UUID | None = None
    rcm_igst_payable_ledger_id: uuid.UUID | None = None
    rcm_cess_payable_ledger_id: uuid.UUID | None = None
    round_off_ledger_id: uuid.UUID | None = None
    e_invoice_threshold_note: str | None = None
    eway_bill_threshold_note: str | None = None
    rule_verification_status: Literal[
        "UNVERIFIED_USER_CONFIGURED", "VERIFIED_BY_PRACTITIONER"
    ] = "UNVERIFIED_USER_CONFIGURED"
    verified_by_note: str | None = None

    @model_validator(mode="after")
    def validate_gstin_and_state(self) -> "GstSettingsUpsertRequest":
        if self.gstin:
            clean_gstin, inferred_state, _ = validate_gstin(self.gstin)
            self.gstin = clean_gstin
            if self.state_code and self.state_code != inferred_state:
                raise ValueError("State code must match the first 2 digits of GSTIN.")
            self.state_code = inferred_state
        elif self.state_code:
            self.state_code = validate_state_code(self.state_code)
        return self


class GstSettingsResponse(BaseModel):
    """Company GST configuration."""

    id: uuid.UUID
    company_id: uuid.UUID
    gstin: str | None
    state_code: str | None
    registration_type: GstRegistrationType
    output_cgst_ledger_id: uuid.UUID | None
    output_sgst_ledger_id: uuid.UUID | None
    output_igst_ledger_id: uuid.UUID | None
    output_cess_ledger_id: uuid.UUID | None
    input_cgst_ledger_id: uuid.UUID | None
    input_sgst_ledger_id: uuid.UUID | None
    input_igst_ledger_id: uuid.UUID | None
    input_cess_ledger_id: uuid.UUID | None
    rcm_cgst_payable_ledger_id: uuid.UUID | None
    rcm_sgst_payable_ledger_id: uuid.UUID | None
    rcm_igst_payable_ledger_id: uuid.UUID | None
    rcm_cess_payable_ledger_id: uuid.UUID | None
    round_off_ledger_id: uuid.UUID | None
    e_invoice_threshold_note: str | None
    eway_bill_threshold_note: str | None
    rule_verification_status: str
    verified_by_note: str | None


class GstPartyCreateRequest(BaseModel):
    """Create a Customer or Supplier GST master linked to an accounting ledger."""

    ledger_id: uuid.UUID
    party_type: GstPartyType
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    legal_name: str = Field(min_length=2, max_length=200)
    trade_name: str | None = Field(default=None, max_length=200)
    registration_type: GstRegistrationType = "REGULAR"
    gstin: str | None = None
    pan: str | None = None
    state_code: str | None = None
    billing_address: str | None = None
    shipping_address: str | None = None
    email: str | None = None
    phone: str | None = None
    credit_days: int | None = Field(default=None, ge=0, le=3650)

    @field_validator("code")
    @classmethod
    def uppercase_code(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def validate_party_tax_ids(self) -> "GstPartyCreateRequest":
        if self.pan:
            self.pan = validate_pan(self.pan)
        if self.gstin:
            clean_gstin, gst_state, gst_pan = validate_gstin(self.gstin)
            self.gstin = clean_gstin
            if self.pan and self.pan != gst_pan:
                raise ValueError("PAN does not match digits 3-12 of the provided GSTIN.")
            self.pan = gst_pan
            if self.state_code and self.state_code != gst_state:
                raise ValueError("State code does not match the first 2 digits of GSTIN.")
            self.state_code = gst_state
        elif self.registration_type in ("REGULAR", "COMPOSITION", "SEZ_WITH_PAY", "SEZ_WITHOUT_PAY"):
            raise ValueError(f"GSTIN is required for registration type '{self.registration_type}'.")
        elif self.state_code:
            self.state_code = validate_state_code(self.state_code)
        return self


class GstPartyResponse(BaseModel):
    """Customer/Supplier master representation."""

    id: uuid.UUID
    company_id: uuid.UUID
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    party_type: GstPartyType
    code: str
    legal_name: str
    trade_name: str | None
    registration_type: GstRegistrationType
    gstin: str | None
    pan: str | None
    state_code: str | None
    billing_address: str | None
    shipping_address: str | None
    email: str | None
    phone: str | None
    credit_days: int | None
    is_active: bool


class HsnSacCreateRequest(BaseModel):
    """Create HSN (Goods) or SAC (Services) code."""

    code: str = Field(min_length=4, max_length=12, pattern=r"^[0-9]+$")
    supply_type: GstSupplyType
    description: str = Field(min_length=2, max_length=300)
    uqc: str = Field(default="NOS", min_length=2, max_length=12)

    @field_validator("uqc")
    @classmethod
    def uppercase_uqc(cls, v: str) -> str:
        return v.strip().upper()


class HsnSacResponse(BaseModel):
    """HSN/SAC code representation."""

    id: uuid.UUID
    company_id: uuid.UUID
    code: str
    supply_type: GstSupplyType
    description: str
    uqc: str
    is_active: bool


class GstTaxRuleCreateRequest(BaseModel):
    """Create a configurable, effective-dated, versioned GST tax rule."""

    rule_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    version: int = Field(default=1, ge=1)
    hsn_sac_id: uuid.UUID | None = None
    supply_type: Literal["GOODS", "SERVICES", "ALL"] = "ALL"
    taxability: Literal["TAXABLE", "EXEMPT", "NIL_RATED", "NON_GST"] = "TAXABLE"
    cgst_rate: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), le=Decimal("100"))
    sgst_rate: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), le=Decimal("100"))
    igst_rate: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), le=Decimal("100"))
    cess_rate: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), le=Decimal("100"))
    is_reverse_charge_default: bool = False
    itc_eligible_default: bool = True
    effective_from: date
    effective_to: date | None = None
    notification_reference: str | None = Field(default=None, max_length=160)
    verification_status: Literal["PENDING_VERIFICATION", "VERIFIED"] = "PENDING_VERIFICATION"

    @field_validator("rule_code")
    @classmethod
    def uppercase_rule_code(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def validate_rule_consistency(self) -> "GstTaxRuleCreateRequest":
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("effective_to must be on or after effective_from.")
        if self.taxability != "TAXABLE" and (
            self.cgst_rate > 0 or self.sgst_rate > 0 or self.igst_rate > 0 or self.cess_rate > 0
        ):
            raise ValueError("Exempt, Nil-Rated, and Non-GST rules must have 0% tax rates.")
        if self.igst_rate != (self.cgst_rate + self.sgst_rate):
            raise ValueError("igst_rate must equal cgst_rate + sgst_rate.")
        return self


class GstTaxRuleResponse(BaseModel):
    """Versioned tax rule representation."""

    id: uuid.UUID
    company_id: uuid.UUID
    rule_code: str
    version: int
    hsn_sac_id: uuid.UUID | None
    hsn_sac_code: str | None
    supply_type: str
    taxability: str
    cgst_rate: str
    sgst_rate: str
    igst_rate: str
    cess_rate: str
    is_reverse_charge_default: bool
    itc_eligible_default: bool
    effective_from: date
    effective_to: date | None
    notification_reference: str | None
    verification_status: str
    is_active: bool


class GstInvoiceLineInput(BaseModel):
    """Input line for Sales Invoice, Purchase Bill, Credit Note, or Debit Note."""

    hsn_sac_id: uuid.UUID | None = None
    supply_type: GstSupplyType = "GOODS"
    description: str = Field(min_length=1, max_length=300)
    account_ledger_id: uuid.UUID
    quantity: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=4)
    uqc: str = Field(default="NOS", min_length=2, max_length=12)
    unit_price: Decimal = Field(ge=Decimal("0"), max_digits=18, decimal_places=4)
    discount_percent: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), le=Decimal("100"))
    tax_rule_id: uuid.UUID | None = None
    stock_item_id: uuid.UUID | None = None
    godown_id: uuid.UUID | None = None
    batch_id: uuid.UUID | None = None
    txn_unit_id: uuid.UUID | None = None
    serial_numbers: list[str] = Field(default_factory=list)


class GstInvoiceCreateRequest(BaseModel):
    """Create a GST Sales Invoice, Purchase Bill, Credit Note, or Debit Note."""

    financial_year_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    document_type: GstDocumentType
    document_date: date
    due_date: date | None = None
    party_id: uuid.UUID
    original_invoice_id: uuid.UUID | None = None
    supplier_invoice_number: str | None = Field(default=None, max_length=64)
    supplier_invoice_date: date | None = None
    place_of_supply_state_code: str | None = None
    pricing_mode: GstPricingMode = "EXCLUSIVE"
    is_reverse_charge: bool = False
    itc_eligibility: GstItcEligibility | None = None
    apply_round_off: bool = True
    notes: str | None = Field(default=None, max_length=2000)
    lines: list[GstInvoiceLineInput] = Field(min_length=1)


class GstInvoiceLineResponse(BaseModel):
    """Computed GST line item."""

    id: uuid.UUID
    line_number: int
    hsn_sac_id: uuid.UUID | None
    hsn_sac_code: str | None
    supply_type: GstSupplyType
    description: str
    account_ledger_id: uuid.UUID
    account_ledger_code: str
    account_ledger_name: str
    quantity: str
    uqc: str
    unit_price: str
    discount_percent: str
    discount_amount: str
    tax_rule_id: uuid.UUID | None
    taxability: str
    cgst_rate: str
    sgst_rate: str
    igst_rate: str
    cess_rate: str
    taxable_value: str
    cgst_amount: str
    sgst_amount: str
    igst_amount: str
    cess_amount: str
    line_total: str
    stock_item_id: uuid.UUID | None = None
    godown_id: uuid.UUID | None = None
    batch_id: uuid.UUID | None = None
    txn_unit_id: uuid.UUID | None = None
    serial_numbers: list[str] = Field(default_factory=list)


class GstInvoiceResponse(BaseModel):
    """GST invoice/bill/note full summary."""

    id: uuid.UUID
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    branch_id: uuid.UUID | None
    document_type: GstDocumentType
    document_number: str | None
    status: str
    document_date: date
    due_date: date | None
    party_id: uuid.UUID
    party_name: str
    party_gstin: str | None
    party_registration_type: GstRegistrationType
    original_invoice_id: uuid.UUID | None
    supplier_invoice_number: str | None
    supplier_invoice_date: date | None
    place_of_supply_state_code: str
    company_state_code: str
    supply_scope: Literal["INTRA_STATE", "INTER_STATE"]
    pricing_mode: GstPricingMode
    is_reverse_charge: bool
    itc_eligibility: GstItcEligibility
    currency_code: str
    exchange_rate: str
    gross_amount: str
    discount_total: str
    taxable_value: str
    cgst_total: str
    sgst_total: str
    igst_total: str
    cess_total: str
    round_off_amount: str
    grand_total: str
    voucher_id: uuid.UUID | None
    e_invoice_status: str
    irn: str | None
    eway_bill_status: str
    eway_bill_number: str | None
    notes: str | None
    lines: list[GstInvoiceLineResponse]
    created_at: datetime


class GstReconciliationInputRow(BaseModel):
    """Single portal GSTR-2B/2A counterparty record to reconcile against books."""

    counterparty_gstin: str
    document_number: str
    document_date: date
    taxable_value: Decimal = Field(ge=Decimal("0"))
    tax_total: Decimal = Field(ge=Decimal("0"))


class GstReconciliationRunRequest(BaseModel):
    """Batch of portal rows to reconcile against company purchase books."""

    from_date: date
    to_date: date
    portal_rows: list[GstReconciliationInputRow]


class GstReconciliationRowResponse(BaseModel):
    """Reconciliation row outcome."""

    id: uuid.UUID
    counterparty_gstin: str
    document_number: str
    document_date: date
    portal_taxable_value: str
    portal_tax_total: str
    books_taxable_value: str
    books_tax_total: str
    variance_amount: str
    match_status: str
    matched_invoice_id: uuid.UUID | None


class Gstr1SummaryResponse(BaseModel):
    """GSTR-1 preparation tables and GL reconciliation."""

    company_id: uuid.UUID
    from_date: date
    to_date: date
    b2b: list[dict[str, Any]]
    b2cl: list[dict[str, Any]]
    b2cs: list[dict[str, Any]]
    cdnr: list[dict[str, Any]]
    hsn_summary: list[dict[str, Any]]
    total_taxable_value: str
    total_tax: str
    gl_reconciled: bool
    gl_difference: str
    compliance_notice: str


class Gstr3bSummaryResponse(BaseModel):
    """GSTR-3B working summary."""

    company_id: uuid.UUID
    from_date: date
    to_date: date
    table_3_1_a_outward_taxable: dict[str, str]
    table_3_1_d_inward_rcm: dict[str, str]
    table_3_1_e_exempt_nil_non_gst: str
    table_4_itc_eligible: dict[str, str]
    table_4_itc_ineligible: dict[str, str]
    net_tax_payable_working: dict[str, str]
    compliance_notice: str
