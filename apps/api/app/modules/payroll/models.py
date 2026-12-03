"""Normalized PostgreSQL models for Payroll, Attendance, Leave, Statutory Rules & GL Liabilities."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, MoneyNumeric, TimestampMixin, UUIDPrimaryKeyMixin, zero_money


class PayrollCompanySettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-company payroll GL ledgers, statutory establishment IDs & verification status."""

    __tablename__ = "payroll_company_settings"
    __table_args__ = (UniqueConstraint("company_id", name="uq_payroll_settings_company"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    pf_establishment_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    esi_employer_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    pt_registration_number: Mapped[str | None] = mapped_column(String(48), nullable=True)
    lwf_registration_number: Mapped[str | None] = mapped_column(String(48), nullable=True)

    salary_expense_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    employer_statutory_expense_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    salary_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    pf_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    esi_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    pt_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    tds_salary_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    other_deduction_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_payment_bank_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )

    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNVERIFIED_USER_CONFIGURED"
    )
    verified_by_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class PayrollDepartment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Company department optionally mapped to CostCentre and Branch."""

    __tablename__ = "payroll_departments"
    __table_args__ = (UniqueConstraint("company_id", "code", name="uq_payroll_dept_company_code"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    cost_centre_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="SET NULL"), nullable=True
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Employee(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Employee master with statutory identifiers, org allocation & encrypted bank details."""

    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("company_id", "employee_code", name="uq_employee_company_code"),
        CheckConstraint(
            "employment_status IN ('ACTIVE', 'ON_LEAVE', 'SUSPENDED', 'EXITED')",
            name="employee_valid_status",
        ),
        Index("ix_employees_company_dept", "company_id", "department_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    employee_code: Mapped[str] = mapped_column(String(32), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(24), nullable=True)
    designation: Mapped[str | None] = mapped_column(String(100), nullable=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payroll_departments.id", ondelete="SET NULL"), nullable=True
    )
    cost_centre_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="SET NULL"), nullable=True
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    date_of_joining: Mapped[date] = mapped_column(Date, nullable=False)
    date_of_exit: Mapped[date | None] = mapped_column(Date, nullable=True)
    employment_status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")

    pan: Mapped[str | None] = mapped_column(String(10), nullable=True)
    uan: Mapped[str | None] = mapped_column(String(16), nullable=True)
    pf_member_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    esi_ip_number: Mapped[str | None] = mapped_column(String(24), nullable=True)
    state_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    tax_regime_label: Mapped[str] = mapped_column(String(40), nullable=False, default="CONFIGURED_DEFAULT")

    pf_applicable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    esi_applicable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pt_applicable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    tds_applicable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bank_ifsc: Mapped[str | None] = mapped_column(String(16), nullable=True)
    bank_account_masked: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bank_account_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)


class PayComponent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Configurable Earning, Deduction, or Employer Contribution element."""

    __tablename__ = "pay_components"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_pay_comp_company_code"),
        CheckConstraint(
            "component_type IN ('EARNING', 'DEDUCTION', 'EMPLOYER_CONTRIBUTION')",
            name="pay_comp_valid_type",
        ),
        CheckConstraint(
            "calculation_basis IN ('FIXED', 'PERCENT_OF_BASIC', 'ATTENDANCE_PRORATED')",
            name="pay_comp_valid_basis",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    component_type: Mapped[str] = mapped_column(String(24), nullable=False)
    calculation_basis: Mapped[str] = mapped_column(String(24), nullable=False, default="ATTENDANCE_PRORATED")
    is_basic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_pf_wage: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_esi_wage: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_taxable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    default_rate_or_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PayrollStatutoryRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Versioned, effective-dated Indian statutory payroll deduction rule requiring official verification."""

    __tablename__ = "payroll_statutory_rules"
    __table_args__ = (
        UniqueConstraint("company_id", "rule_code", "version", name="uq_payroll_stat_rule_ver"),
        CheckConstraint(
            "statutory_type IN ('EPF', 'ESI', 'PT', 'LWF', 'TDS_SALARY', 'CUSTOM_STATUTORY')",
            name="payroll_stat_valid_type",
        ),
        CheckConstraint(
            "verification_status IN ('UNVERIFIED_USER_CONFIGURED', 'USER_VERIFIED')",
            name="payroll_stat_valid_verif",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    statutory_type: Mapped[str] = mapped_column(String(24), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    state_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)

    employee_rate_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=zero_money, nullable=False)
    employer_rate_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=zero_money, nullable=False)
    wage_ceiling: Mapped[Decimal | None] = mapped_column(MoneyNumeric, nullable=True)
    min_gross_threshold: Mapped[Decimal | None] = mapped_column(MoneyNumeric, nullable=True)
    max_gross_threshold: Mapped[Decimal | None] = mapped_column(MoneyNumeric, nullable=True)
    fixed_employee_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    fixed_employer_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    slabs_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    liability_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNVERIFIED_USER_CONFIGURED"
    )
    official_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SalaryStructure(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Salary template containing earning & deduction component formulas."""

    __tablename__ = "salary_structures"
    __table_args__ = (UniqueConstraint("company_id", "code", name="uq_sal_struct_company_code"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    lines: Mapped[list["SalaryStructureLine"]] = relationship(
        back_populates="structure", cascade="all, delete-orphan", order_by="SalaryStructureLine.line_number"
    )


class SalaryStructureLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Component line inside a salary structure."""

    __tablename__ = "salary_structure_lines"
    __table_args__ = (UniqueConstraint("structure_id", "component_id", name="uq_sal_struct_line_comp"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    structure_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("salary_structures.id", ondelete="CASCADE"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    component_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pay_components.id", ondelete="RESTRICT"), nullable=False
    )
    amount_or_percent: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    structure: Mapped[SalaryStructure] = relationship(back_populates="lines")


class EmployeeSalaryAssignment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Effective-dated salary assignment binding an Employee to a SalaryStructure and base pay."""

    __tablename__ = "employee_salary_assignments"
    __table_args__ = (Index("ix_emp_sal_assign_emp", "company_id", "employee_id", "effective_from"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False
    )
    structure_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("salary_structures.id", ondelete="RESTRICT"), nullable=False
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    monthly_base_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    component_overrides_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LeaveType(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Configurable leave type (Paid Casual/Earned Leave vs Unpaid LOP)."""

    __tablename__ = "leave_types"
    __table_args__ = (UniqueConstraint("company_id", "code", name="uq_leave_type_company_code"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    annual_quota_days: Mapped[Decimal] = mapped_column(Numeric(7, 2, asdecimal=True), default=Decimal("12.00"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LeaveRequest(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Employee leave application affecting paid quota and unpaid LOP proration."""

    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("days_count > 0", name="leave_req_days_positive"),
        CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED')", name="leave_req_valid_status"),
        Index("ix_leave_reqs_emp_dates", "company_id", "employee_id", "from_date", "to_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False
    )
    leave_type_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("leave_types.id", ondelete="RESTRICT"), nullable=False
    )
    from_date: Mapped[date] = mapped_column(Date, nullable=False)
    to_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_count: Mapped[Decimal] = mapped_column(Numeric(7, 2, asdecimal=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AttendanceEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Daily employee attendance log driving payable-days & overtime calculations."""

    __tablename__ = "attendance_entries"
    __table_args__ = (
        UniqueConstraint("company_id", "employee_id", "attendance_date", name="uq_attendance_emp_date"),
        CheckConstraint(
            "status IN ('PRESENT', 'ABSENT', 'HALF_DAY', 'PAID_LEAVE', 'UNPAID_LEAVE', 'HOLIDAY', 'WEEK_OFF')",
            name="attendance_valid_status",
        ),
        CheckConstraint("overtime_hours >= 0", name="attendance_ot_non_neg"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PRESENT")
    overtime_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2, asdecimal=True), default=Decimal("0.00"), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(200), nullable=True)


class PayrollRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Payroll period cycle -> Calculation -> Approval -> GL Journal Voucher -> Liability Settlement."""

    __tablename__ = "payroll_runs"
    __table_args__ = (
        UniqueConstraint("company_id", "run_number", name="uq_payroll_run_company_num"),
        CheckConstraint(
            "status IN ('CALCULATED', 'APPROVED', 'POSTED', 'REVERSED')",
            name="payroll_run_valid_status",
        ),
        Index("ix_payroll_runs_company_period", "company_id", "pay_period_start", "pay_period_end"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    financial_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False
    )
    run_number: Mapped[str] = mapped_column(String(48), nullable=False)
    pay_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    pay_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    posting_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="CALCULATED")

    total_gross_earnings: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_employee_deductions: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_net_pay: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_employer_contributions: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    reversal_voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lines: Mapped[list["PayrollRunLine"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="PayrollRunLine.payslip_number"
    )
    liabilities: Mapped[list["PayrollLiability"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="PayrollLiability.liability_type"
    )


class PayrollRunLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-employee calculated Payslip within a PayrollRun."""

    __tablename__ = "payroll_run_lines"
    __table_args__ = (
        UniqueConstraint("payroll_run_id", "employee_id", name="uq_payroll_line_emp"),
        UniqueConstraint("company_id", "payslip_number", name="uq_payroll_payslip_num"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    payroll_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payroll_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("employees.id", ondelete="RESTRICT"), nullable=False
    )
    cost_centre_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="SET NULL"), nullable=True
    )
    payslip_number: Mapped[str] = mapped_column(String(48), nullable=False)

    calendar_days: Mapped[Decimal] = mapped_column(Numeric(7, 2, asdecimal=True), nullable=False)
    payable_days: Mapped[Decimal] = mapped_column(Numeric(7, 2, asdecimal=True), nullable=False)
    lop_days: Mapped[Decimal] = mapped_column(Numeric(7, 2, asdecimal=True), default=Decimal("0.00"), nullable=False)
    overtime_hours: Mapped[Decimal] = mapped_column(Numeric(7, 2, asdecimal=True), default=Decimal("0.00"), nullable=False)

    gross_earnings: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    pf_employee: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    pf_employer: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    esi_employee: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    esi_employer: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    pt_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    tds_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    other_deductions: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_deductions: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    net_pay: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_employer_contributions: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    components_breakdown_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    run: Mapped[PayrollRun] = relationship(back_populates="lines")


class PayrollLiability(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Subledger payable for Net Salaries & Statutory Withholdings tracked against Payment Vouchers."""

    __tablename__ = "payroll_liabilities"
    __table_args__ = (
        CheckConstraint(
            "liability_type IN ('NET_SALARY', 'EPF', 'ESI', 'PT', 'LWF', 'TDS_SALARY', 'OTHER_DEDUCTION')",
            name="payroll_liab_valid_type",
        ),
        CheckConstraint("status IN ('OPEN', 'PARTIAL', 'PAID', 'REVERSED')", name="payroll_liab_valid_status"),
        CheckConstraint("assessed_amount >= 0 AND paid_amount >= 0", name="payroll_liab_amt_non_neg"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payroll_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payroll_runs.id", ondelete="CASCADE"), nullable=False
    )
    liability_type: Mapped[str] = mapped_column(String(24), nullable=False)
    ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )
    assessed_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    balance_due: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    run: Mapped[PayrollRun] = relationship(back_populates="liabilities")
    payments: Mapped[list["PayrollPaymentRecord"]] = relationship(
        back_populates="liability", cascade="all, delete-orphan", order_by="PayrollPaymentRecord.payment_date"
    )


class PayrollPaymentRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Remittance / Salary disbursement trace record linking PayrollLiability to atomic GL PAYMENT Voucher."""

    __tablename__ = "payroll_payment_records"
    __table_args__ = (CheckConstraint("amount_paid > 0", name="payroll_pay_amt_positive"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    liability_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payroll_liabilities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    bank_ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )
    amount_paid: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    payment_reference: Mapped[str | None] = mapped_column(String(96), nullable=True)
    voucher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="RESTRICT"), nullable=False
    )
    paid_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    liability: Mapped[PayrollLiability] = relationship(back_populates="payments")
