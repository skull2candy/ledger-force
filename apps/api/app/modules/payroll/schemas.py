"""Pydantic schemas for Payroll, Employees, Attendance, Leave, Statutory Rules & Liabilities."""

from datetime import date, datetime
from decimal import Decimal
import re
from typing import Literal
import uuid

from pydantic import BaseModel, Field, field_validator

from app.modules.gst.validators import validate_pan

EmploymentStatus = Literal["ACTIVE", "ON_LEAVE", "SUSPENDED", "EXITED"]
ComponentType = Literal["EARNING", "DEDUCTION", "EMPLOYER_CONTRIBUTION"]
CalculationBasis = Literal["FIXED", "PERCENT_OF_BASIC", "ATTENDANCE_PRORATED"]
PayrollStatutoryType = Literal["EPF", "ESI", "PT", "LWF", "TDS_SALARY", "CUSTOM_STATUTORY"]
VerificationStatus = Literal["UNVERIFIED_USER_CONFIGURED", "USER_VERIFIED"]
LeaveStatus = Literal["PENDING", "APPROVED", "REJECTED"]
AttendanceStatus = Literal["PRESENT", "ABSENT", "HALF_DAY", "PAID_LEAVE", "UNPAID_LEAVE", "HOLIDAY", "WEEK_OFF"]
PayrollRunStatus = Literal["CALCULATED", "APPROVED", "POSTED", "REVERSED"]

IFSC_PATTERN = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


class PayrollSettingsUpsertRequest(BaseModel):
    pf_establishment_code: str | None = Field(default=None, max_length=48)
    esi_employer_code: str | None = Field(default=None, max_length=48)
    pt_registration_number: str | None = Field(default=None, max_length=48)
    lwf_registration_number: str | None = Field(default=None, max_length=48)
    salary_expense_ledger_id: uuid.UUID | None = None
    employer_statutory_expense_ledger_id: uuid.UUID | None = None
    salary_payable_ledger_id: uuid.UUID | None = None
    pf_payable_ledger_id: uuid.UUID | None = None
    esi_payable_ledger_id: uuid.UUID | None = None
    pt_payable_ledger_id: uuid.UUID | None = None
    tds_salary_payable_ledger_id: uuid.UUID | None = None
    other_deduction_payable_ledger_id: uuid.UUID | None = None
    default_payment_bank_ledger_id: uuid.UUID | None = None
    verification_status: VerificationStatus = "UNVERIFIED_USER_CONFIGURED"
    verified_by_note: str | None = None


class PayrollSettingsResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    pf_establishment_code: str | None
    esi_employer_code: str | None
    pt_registration_number: str | None
    lwf_registration_number: str | None
    salary_expense_ledger_id: uuid.UUID | None
    employer_statutory_expense_ledger_id: uuid.UUID | None
    salary_payable_ledger_id: uuid.UUID | None
    pf_payable_ledger_id: uuid.UUID | None
    esi_payable_ledger_id: uuid.UUID | None
    pt_payable_ledger_id: uuid.UUID | None
    tds_salary_payable_ledger_id: uuid.UUID | None
    other_deduction_payable_ledger_id: uuid.UUID | None
    default_payment_bank_ledger_id: uuid.UUID | None
    verification_status: VerificationStatus
    verified_by_note: str | None
    compliance_notice: str


class PayrollDepartmentCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    cost_centre_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None


class PayrollDepartmentResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    code: str
    name: str
    cost_centre_id: uuid.UUID | None
    cost_centre_code: str | None
    branch_id: uuid.UUID | None
    is_active: bool


class EmployeeCreateRequest(BaseModel):
    employee_code: str = Field(min_length=2, max_length=32)
    full_name: str = Field(min_length=2, max_length=160)
    email: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=24)
    designation: str | None = Field(default=None, max_length=100)
    department_id: uuid.UUID | None = None
    cost_centre_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    date_of_joining: date
    employment_status: EmploymentStatus = "ACTIVE"
    pan: str | None = Field(default=None, max_length=10)
    uan: str | None = Field(default=None, max_length=16)
    pf_member_id: str | None = Field(default=None, max_length=32)
    esi_ip_number: str | None = Field(default=None, max_length=24)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    tax_regime_label: str = Field(default="CONFIGURED_DEFAULT", max_length=40)
    pf_applicable: bool = True
    esi_applicable: bool = False
    pt_applicable: bool = True
    tds_applicable: bool = False
    bank_name: str | None = Field(default=None, max_length=120)
    bank_ifsc: str | None = Field(default=None, max_length=16)
    bank_account_number: str | None = Field(default=None, max_length=32)

    @field_validator("pan")
    @classmethod
    def check_pan(cls, val: str | None) -> str | None:
        if val is None or not val.strip():
            return None
        clean = val.strip().upper()
        if not validate_pan(clean):
            raise ValueError("Invalid PAN format (expected AAAAA9999A).")
        return clean

    @field_validator("bank_ifsc")
    @classmethod
    def check_ifsc(cls, val: str | None) -> str | None:
        if val is None or not val.strip():
            return None
        clean = val.strip().upper()
        if not IFSC_PATTERN.match(clean):
            raise ValueError("Invalid IFSC format (expected 11 chars AAAA0BBBBBB).")
        return clean


class EmployeeResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    employee_code: str
    full_name: str
    email: str | None
    phone: str | None
    designation: str | None
    department_id: uuid.UUID | None
    department_name: str | None
    cost_centre_id: uuid.UUID | None
    branch_id: uuid.UUID | None
    date_of_joining: date
    date_of_exit: date | None
    employment_status: EmploymentStatus
    pan: str | None
    uan: str | None
    pf_member_id: str | None
    esi_ip_number: str | None
    state_code: str | None
    tax_regime_label: str
    pf_applicable: bool
    esi_applicable: bool
    pt_applicable: bool
    tds_applicable: bool
    bank_name: str | None
    bank_ifsc: str | None
    bank_account_masked: str | None


class PayComponentCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    component_type: ComponentType
    calculation_basis: CalculationBasis = "ATTENDANCE_PRORATED"
    is_basic: bool = False
    is_pf_wage: bool = False
    is_esi_wage: bool = True
    is_taxable: bool = True
    default_rate_or_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    ledger_id: uuid.UUID | None = None


class PayComponentResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    code: str
    name: str
    component_type: ComponentType
    calculation_basis: CalculationBasis
    is_basic: bool
    is_pf_wage: bool
    is_esi_wage: bool
    is_taxable: bool
    default_rate_or_amount: str
    ledger_id: uuid.UUID | None
    is_active: bool


class StatutorySlabInput(BaseModel):
    min_amount: Decimal = Field(ge=Decimal("0"))
    max_amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    rate_percent: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    fixed_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class PayrollStatutoryRuleCreateRequest(BaseModel):
    rule_code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    statutory_type: PayrollStatutoryType
    version: int = Field(default=1, ge=1)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    effective_from: date
    effective_to: date | None = None
    employee_rate_percent: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))
    employer_rate_percent: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))
    wage_ceiling: Decimal | None = Field(default=None, ge=Decimal("0"))
    min_gross_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_gross_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))
    fixed_employee_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    fixed_employer_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    slabs: list[StatutorySlabInput] = Field(default_factory=list)
    liability_ledger_id: uuid.UUID | None = None
    verification_status: VerificationStatus = "UNVERIFIED_USER_CONFIGURED"
    official_reference: str | None = Field(default=None, max_length=255)


class PayrollStatutoryRuleResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    rule_code: str
    name: str
    statutory_type: PayrollStatutoryType
    version: int
    state_code: str | None
    effective_from: date
    effective_to: date | None
    employee_rate_percent: str
    employer_rate_percent: str
    wage_ceiling: str | None
    min_gross_threshold: str | None
    max_gross_threshold: str | None
    fixed_employee_amount: str
    fixed_employer_amount: str
    slabs: list[StatutorySlabInput]
    liability_ledger_id: uuid.UUID | None
    verification_status: VerificationStatus
    official_reference: str | None
    is_active: bool
    compliance_notice: str


class SalaryStructureLineInput(BaseModel):
    component_id: uuid.UUID
    amount_or_percent: Decimal = Field(ge=Decimal("0"))


class SalaryStructureCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    description: str | None = None
    lines: list[SalaryStructureLineInput] = Field(min_length=1)


class SalaryStructureLineResponse(BaseModel):
    id: uuid.UUID
    line_number: int
    component_id: uuid.UUID
    component_code: str
    component_name: str
    component_type: ComponentType
    calculation_basis: CalculationBasis
    amount_or_percent: str


class SalaryStructureResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    code: str
    name: str
    description: str | None
    is_active: bool
    lines: list[SalaryStructureLineResponse]


class EmployeeSalaryAssignRequest(BaseModel):
    employee_id: uuid.UUID
    structure_id: uuid.UUID
    effective_from: date
    monthly_base_amount: Decimal = Field(gt=Decimal("0"))


class EmployeeSalaryAssignmentResponse(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    employee_name: str
    structure_id: uuid.UUID
    structure_code: str
    effective_from: date
    monthly_base_amount: str


class LeaveTypeCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=100)
    is_paid: bool = True
    annual_quota_days: Decimal = Field(default=Decimal("12.00"), ge=Decimal("0"))


class LeaveTypeResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    code: str
    name: str
    is_paid: bool
    annual_quota_days: str
    is_active: bool


class LeaveRequestCreateRequest(BaseModel):
    employee_id: uuid.UUID
    leave_type_id: uuid.UUID
    from_date: date
    to_date: date
    days_count: Decimal = Field(gt=Decimal("0"))
    reason: str | None = Field(default=None, max_length=255)


class LeaveRequestResponse(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    employee_name: str
    leave_type_id: uuid.UUID
    leave_type_code: str
    leave_type_name: str
    is_paid: bool
    from_date: date
    to_date: date
    days_count: str
    reason: str | None
    status: LeaveStatus


class AttendanceBatchEntryInput(BaseModel):
    employee_id: uuid.UUID
    attendance_date: date
    status: AttendanceStatus = "PRESENT"
    overtime_hours: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=200)


class AttendanceBatchRequest(BaseModel):
    entries: list[AttendanceBatchEntryInput] = Field(min_length=1)


class AttendanceEntryResponse(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    employee_name: str
    attendance_date: date
    status: AttendanceStatus
    overtime_hours: str
    notes: str | None


class PayrollEmployeeOverrideInput(BaseModel):
    employee_id: uuid.UUID
    extra_lop_days: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    overtime_pay: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    bonus_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    manual_tds_override: Decimal | None = Field(default=None, ge=Decimal("0"))
    extra_other_deduction: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))


class PayrollRunCreateRequest(BaseModel):
    financial_year_id: uuid.UUID | None = None
    pay_period_start: date
    pay_period_end: date
    posting_date: date
    employee_ids: list[uuid.UUID] | None = None
    overrides: list[PayrollEmployeeOverrideInput] = Field(default_factory=list)
    notes: str | None = None


class PayslipComponentRow(BaseModel):
    component_code: str
    component_name: str
    component_type: ComponentType
    amount: str


class PayrollRunLineResponse(BaseModel):
    id: uuid.UUID
    payroll_run_id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    employee_name: str
    department_name: str | None
    cost_centre_id: uuid.UUID | None
    payslip_number: str
    calendar_days: str
    payable_days: str
    lop_days: str
    overtime_hours: str
    gross_earnings: str
    pf_employee: str
    pf_employer: str
    esi_employee: str
    esi_employer: str
    pt_amount: str
    tds_amount: str
    other_deductions: str
    total_deductions: str
    net_pay: str
    total_employer_contributions: str
    components: list[PayslipComponentRow]


class PayrollLiabilityResponse(BaseModel):
    id: uuid.UUID
    payroll_run_id: uuid.UUID
    liability_type: str
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    assessed_amount: str
    paid_amount: str
    balance_due: str
    status: str
    due_date: date | None


class PayrollRunResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    run_number: str
    pay_period_start: date
    pay_period_end: date
    posting_date: date
    status: PayrollRunStatus
    total_gross_earnings: str
    total_employee_deductions: str
    total_net_pay: str
    total_employer_contributions: str
    voucher_id: uuid.UUID | None
    reversal_voucher_id: uuid.UUID | None
    notes: str | None
    compliance_notice: str
    warnings: list[str] = Field(default_factory=list)
    lines: list[PayrollRunLineResponse]
    liabilities: list[PayrollLiabilityResponse]


class PayrollLiabilityPayRequest(BaseModel):
    payment_date: date
    bank_ledger_id: uuid.UUID | None = None
    amount: Decimal = Field(gt=Decimal("0"))
    payment_reference: str | None = Field(default=None, max_length=96)


class PayrollReconciliationRow(BaseModel):
    liability_type: str
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    subledger_due: str
    gl_credit_balance: str
    gl_difference: str


class PayrollReconciliationResponse(BaseModel):
    company_id: uuid.UUID
    currency_code: str
    rows: list[PayrollReconciliationRow]
    total_subledger_due: str
    total_gl_balance: str
    total_difference: str
    reconciled: bool
