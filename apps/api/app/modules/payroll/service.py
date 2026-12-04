"""Business logic for Payroll, Employees, Attendance, Leave, Configurable Statutory Deductions & GL Integration."""

import json
import uuid
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.modules.banking.crypto import encrypt_sensitive_field, mask_account_number
from app.modules.companies.models import Branch, Company, FinancialYear
from app.modules.ledger.models import JournalEntry
from app.modules.ledger.schemas import VoucherCreateRequest, VoucherLineInput
from app.modules.ledger.service import create_draft_voucher, post_voucher, reverse_voucher
from app.modules.masters.models import CostCentre, Ledger, LedgerOpeningBalance
from app.modules.payroll.models import (
    AttendanceEntry,
    Employee,
    EmployeeSalaryAssignment,
    LeaveRequest,
    LeaveType,
    PayComponent,
    PayrollCompanySettings,
    PayrollDepartment,
    PayrollLiability,
    PayrollPaymentRecord,
    PayrollRun,
    PayrollRunLine,
    PayrollStatutoryRule,
    SalaryStructure,
    SalaryStructureLine,
)
from app.modules.payroll.schemas import (
    AttendanceBatchRequest,
    AttendanceEntryResponse,
    EmployeeCreateRequest,
    EmployeeResponse,
    EmployeeSalaryAssignmentResponse,
    EmployeeSalaryAssignRequest,
    LeaveRequestCreateRequest,
    LeaveRequestResponse,
    LeaveTypeCreateRequest,
    PayComponentCreateRequest,
    PayComponentResponse,
    PayrollDepartmentCreateRequest,
    PayrollDepartmentResponse,
    PayrollEmployeeOverrideInput,
    PayrollLiabilityPayRequest,
    PayrollLiabilityResponse,
    PayrollReconciliationResponse,
    PayrollReconciliationRow,
    PayrollRunCreateRequest,
    PayrollRunLineResponse,
    PayrollRunResponse,
    PayrollSettingsResponse,
    PayrollSettingsUpsertRequest,
    PayrollStatutoryRuleCreateRequest,
    PayrollStatutoryRuleResponse,
    PayslipComponentRow,
    SalaryStructureCreateRequest,
    SalaryStructureLineResponse,
    SalaryStructureResponse,
    StatutorySlabInput,
)

PAYROLL_COMPLIANCE_NOTICE = (
    "Indian payroll statutory deductions (EPF, ESI, State Professional Tax PT, LWF, and Sec 192 TDS on Salaries) "
    "reflect user-configured versioned rules and must be verified against current official EPFO, ESIC, State PT Act, "
    "and Income Tax Act / Finance Act notifications prior to remittance or filing. Authorized EPFO ECR, ESIC portal, "
    "and TRACES / Form 24Q / Form 16 credentials are required for statutory filing and certification."
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _validate_ledger(db: Session, *, company_id: uuid.UUID, ledger_id: uuid.UUID | None, label: str) -> uuid.UUID | None:
    if ledger_id is None:
        return None
    lid = db.scalar(
        select(Ledger.id).where(Ledger.id == ledger_id, Ledger.company_id == company_id, Ledger.status == "ACTIVE")
    )
    if lid is None:
        raise AppError(code="LEDGER_NOT_FOUND", message=f"Active ledger for '{label}' not found.", status_code=404)
    return lid


def _resolve_fy(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company: Company,
    financial_year_id: uuid.UUID | None,
    session_fy_id: uuid.UUID | None,
    on_date: date,
) -> FinancialYear:
    target_id = financial_year_id or session_fy_id
    if target_id is not None:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.id == target_id,
                FinancialYear.organization_id == organization_id,
                FinancialYear.company_id == company.id,
            )
        )
        if fy is not None:
            return fy
    fy = db.scalar(
        select(FinancialYear).where(
            FinancialYear.organization_id == organization_id,
            FinancialYear.company_id == company.id,
            FinancialYear.start_date <= on_date,
            FinancialYear.end_date >= on_date,
        )
    )
    if fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message=f"No financial year covering {on_date.isoformat()}.",
            status_code=422,
        )
    return fy


def get_or_init_payroll_settings(db: Session, *, organization_id: uuid.UUID, company: Company) -> PayrollCompanySettings:
    s = db.scalar(select(PayrollCompanySettings).where(PayrollCompanySettings.company_id == company.id))
    if s is None:
        s = PayrollCompanySettings(organization_id=organization_id, company_id=company.id)
        db.add(s)
        db.flush()
    return s


def to_settings_response(s: PayrollCompanySettings) -> PayrollSettingsResponse:
    return PayrollSettingsResponse(
        id=s.id,
        company_id=s.company_id,
        pf_establishment_code=s.pf_establishment_code,
        esi_employer_code=s.esi_employer_code,
        pt_registration_number=s.pt_registration_number,
        lwf_registration_number=s.lwf_registration_number,
        salary_expense_ledger_id=s.salary_expense_ledger_id,
        employer_statutory_expense_ledger_id=s.employer_statutory_expense_ledger_id,
        salary_payable_ledger_id=s.salary_payable_ledger_id,
        pf_payable_ledger_id=s.pf_payable_ledger_id,
        esi_payable_ledger_id=s.esi_payable_ledger_id,
        pt_payable_ledger_id=s.pt_payable_ledger_id,
        tds_salary_payable_ledger_id=s.tds_salary_payable_ledger_id,
        other_deduction_payable_ledger_id=s.other_deduction_payable_ledger_id,
        default_payment_bank_ledger_id=s.default_payment_bank_ledger_id,
        verification_status=s.verification_status,  # type: ignore[arg-type]
        verified_by_note=s.verified_by_note,
        compliance_notice=PAYROLL_COMPLIANCE_NOTICE,
    )


def upsert_payroll_settings(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: PayrollSettingsUpsertRequest,
    request_id: str | None,
    ip_address: str | None,
) -> PayrollSettingsResponse:
    s = get_or_init_payroll_settings(db, organization_id=ctx.organization.id, company=company)
    s.pf_establishment_code = payload.pf_establishment_code
    s.esi_employer_code = payload.esi_employer_code
    s.pt_registration_number = payload.pt_registration_number
    s.lwf_registration_number = payload.lwf_registration_number
    s.salary_expense_ledger_id = _validate_ledger(db, company_id=company.id, ledger_id=payload.salary_expense_ledger_id, label="Salary Expense")
    s.employer_statutory_expense_ledger_id = _validate_ledger(
        db, company_id=company.id, ledger_id=payload.employer_statutory_expense_ledger_id, label="Employer Statutory Expense"
    )
    s.salary_payable_ledger_id = _validate_ledger(db, company_id=company.id, ledger_id=payload.salary_payable_ledger_id, label="Salary Payable")
    s.pf_payable_ledger_id = _validate_ledger(db, company_id=company.id, ledger_id=payload.pf_payable_ledger_id, label="PF Payable")
    s.esi_payable_ledger_id = _validate_ledger(db, company_id=company.id, ledger_id=payload.esi_payable_ledger_id, label="ESI Payable")
    s.pt_payable_ledger_id = _validate_ledger(db, company_id=company.id, ledger_id=payload.pt_payable_ledger_id, label="PT Payable")
    s.tds_salary_payable_ledger_id = _validate_ledger(
        db, company_id=company.id, ledger_id=payload.tds_salary_payable_ledger_id, label="Salary TDS Payable"
    )
    s.other_deduction_payable_ledger_id = _validate_ledger(
        db, company_id=company.id, ledger_id=payload.other_deduction_payable_ledger_id, label="Other Deduction Payable"
    )
    s.default_payment_bank_ledger_id = _validate_ledger(
        db, company_id=company.id, ledger_id=payload.default_payment_bank_ledger_id, label="Default Payment Bank"
    )
    s.verification_status = payload.verification_status
    s.verified_by_note = payload.verified_by_note
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.settings.updated",
        entity_type="payroll_settings",
        entity_id=str(s.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"verification_status": s.verification_status},
    )
    db.commit()
    db.refresh(s)
    return to_settings_response(s)


def create_department(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: PayrollDepartmentCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> PayrollDepartmentResponse:
    code = payload.code.strip().upper()
    if db.scalar(select(PayrollDepartment.id).where(PayrollDepartment.company_id == company.id, PayrollDepartment.code == code)):
        raise AppError(code="DUPLICATE_DEPARTMENT_CODE", message=f"Department '{code}' already exists.", status_code=409)
    cc_code: str | None = None
    if payload.cost_centre_id is not None:
        cc = db.scalar(select(CostCentre).where(CostCentre.id == payload.cost_centre_id, CostCentre.company_id == company.id))
        if cc is None:
            raise AppError(code="COST_CENTRE_NOT_FOUND", message="Cost centre not found.", status_code=404)
        cc_code = cc.code
    if payload.branch_id is not None:
        if db.scalar(select(Branch.id).where(Branch.id == payload.branch_id, Branch.company_id == company.id)) is None:
            raise AppError(code="BRANCH_NOT_FOUND", message="Branch not found.", status_code=404)

    dept = PayrollDepartment(
        organization_id=ctx.organization.id,
        company_id=company.id,
        code=code,
        name=payload.name.strip(),
        cost_centre_id=payload.cost_centre_id,
        branch_id=payload.branch_id,
    )
    db.add(dept)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.department.created",
        entity_type="payroll_department",
        entity_id=str(dept.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": dept.code},
    )
    db.commit()
    return PayrollDepartmentResponse(
        id=dept.id,
        company_id=dept.company_id,
        code=dept.code,
        name=dept.name,
        cost_centre_id=dept.cost_centre_id,
        cost_centre_code=cc_code,
        branch_id=dept.branch_id,
        is_active=dept.is_active,
    )


def list_departments(db: Session, *, ctx: TenantContext, company: Company) -> list[PayrollDepartmentResponse]:
    depts = list(
        db.scalars(
            select(PayrollDepartment)
            .where(PayrollDepartment.organization_id == ctx.organization.id, PayrollDepartment.company_id == company.id)
            .order_by(PayrollDepartment.code.asc())
        ).all()
    )
    ccs = {cc.id: cc.code for cc in db.scalars(select(CostCentre).where(CostCentre.company_id == company.id)).all()}
    return [
        PayrollDepartmentResponse(
            id=d.id,
            company_id=d.company_id,
            code=d.code,
            name=d.name,
            cost_centre_id=d.cost_centre_id,
            cost_centre_code=ccs.get(d.cost_centre_id) if d.cost_centre_id else None,
            branch_id=d.branch_id,
            is_active=d.is_active,
        )
        for d in depts
    ]


def create_employee(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: EmployeeCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> EmployeeResponse:
    code = payload.employee_code.strip().upper()
    if db.scalar(select(Employee.id).where(Employee.company_id == company.id, Employee.employee_code == code)):
        raise AppError(code="DUPLICATE_EMPLOYEE_CODE", message=f"Employee '{code}' already exists.", status_code=409)

    dept: PayrollDepartment | None = None
    if payload.department_id is not None:
        dept = db.scalar(
            select(PayrollDepartment).where(PayrollDepartment.id == payload.department_id, PayrollDepartment.company_id == company.id)
        )
        if dept is None:
            raise AppError(code="DEPARTMENT_NOT_FOUND", message="Department not found.", status_code=404)

    eff_cc_id = payload.cost_centre_id or (dept.cost_centre_id if dept else None)
    if eff_cc_id is not None:
        if db.scalar(select(CostCentre.id).where(CostCentre.id == eff_cc_id, CostCentre.company_id == company.id)) is None:
            raise AppError(code="COST_CENTRE_NOT_FOUND", message="Cost centre not found.", status_code=404)

    masked_acct = None
    enc_acct = None
    if payload.bank_account_number and payload.bank_account_number.strip():
        masked_acct = mask_account_number(payload.bank_account_number)
        enc_acct = encrypt_sensitive_field(payload.bank_account_number)

    emp = Employee(
        organization_id=ctx.organization.id,
        company_id=company.id,
        employee_code=code,
        full_name=payload.full_name.strip(),
        email=payload.email,
        phone=payload.phone,
        designation=payload.designation,
        department_id=payload.department_id,
        cost_centre_id=eff_cc_id,
        branch_id=payload.branch_id or (dept.branch_id if dept else None),
        date_of_joining=payload.date_of_joining,
        employment_status=payload.employment_status,
        pan=payload.pan,
        uan=payload.uan,
        pf_member_id=payload.pf_member_id,
        esi_ip_number=payload.esi_ip_number,
        state_code=payload.state_code,
        tax_regime_label=payload.tax_regime_label,
        pf_applicable=payload.pf_applicable,
        esi_applicable=payload.esi_applicable,
        pt_applicable=payload.pt_applicable,
        tds_applicable=payload.tds_applicable,
        bank_name=payload.bank_name,
        bank_ifsc=payload.bank_ifsc,
        bank_account_masked=masked_acct,
        bank_account_encrypted=enc_acct,
    )
    db.add(emp)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.employee.created",
        entity_type="employee",
        entity_id=str(emp.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"employee_code": emp.employee_code},
    )
    db.commit()
    return EmployeeResponse(
        id=emp.id,
        company_id=emp.company_id,
        employee_code=emp.employee_code,
        full_name=emp.full_name,
        email=emp.email,
        phone=emp.phone,
        designation=emp.designation,
        department_id=emp.department_id,
        department_name=dept.name if dept else None,
        cost_centre_id=emp.cost_centre_id,
        branch_id=emp.branch_id,
        date_of_joining=emp.date_of_joining,
        date_of_exit=emp.date_of_exit,
        employment_status=emp.employment_status,  # type: ignore[arg-type]
        pan=emp.pan,
        uan=emp.uan,
        pf_member_id=emp.pf_member_id,
        esi_ip_number=emp.esi_ip_number,
        state_code=emp.state_code,
        tax_regime_label=emp.tax_regime_label,
        pf_applicable=emp.pf_applicable,
        esi_applicable=emp.esi_applicable,
        pt_applicable=emp.pt_applicable,
        tds_applicable=emp.tds_applicable,
        bank_name=emp.bank_name,
        bank_ifsc=emp.bank_ifsc,
        bank_account_masked=emp.bank_account_masked,
    )


def list_employees(db: Session, *, ctx: TenantContext, company: Company) -> list[EmployeeResponse]:
    emps = list(
        db.scalars(
            select(Employee)
            .where(Employee.organization_id == ctx.organization.id, Employee.company_id == company.id)
            .order_by(Employee.employee_code.asc())
        ).all()
    )
    depts = {d.id: d.name for d in db.scalars(select(PayrollDepartment).where(PayrollDepartment.company_id == company.id)).all()}
    return [
        EmployeeResponse(
            id=e.id,
            company_id=e.company_id,
            employee_code=e.employee_code,
            full_name=e.full_name,
            email=e.email,
            phone=e.phone,
            designation=e.designation,
            department_id=e.department_id,
            department_name=depts.get(e.department_id) if e.department_id else None,
            cost_centre_id=e.cost_centre_id,
            branch_id=e.branch_id,
            date_of_joining=e.date_of_joining,
            date_of_exit=e.date_of_exit,
            employment_status=e.employment_status,  # type: ignore[arg-type]
            pan=e.pan,
            uan=e.uan,
            pf_member_id=e.pf_member_id,
            esi_ip_number=e.esi_ip_number,
            state_code=e.state_code,
            tax_regime_label=e.tax_regime_label,
            pf_applicable=e.pf_applicable,
            esi_applicable=e.esi_applicable,
            pt_applicable=e.pt_applicable,
            tds_applicable=e.tds_applicable,
            bank_name=e.bank_name,
            bank_ifsc=e.bank_ifsc,
            bank_account_masked=e.bank_account_masked,
        )
        for e in emps
    ]


def create_pay_component(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: PayComponentCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> PayComponentResponse:
    code = payload.code.strip().upper()
    if db.scalar(select(PayComponent.id).where(PayComponent.company_id == company.id, PayComponent.code == code)):
        raise AppError(code="DUPLICATE_PAY_COMPONENT", message=f"Pay component '{code}' already exists.", status_code=409)
    _validate_ledger(db, company_id=company.id, ledger_id=payload.ledger_id, label=code)

    comp = PayComponent(
        organization_id=ctx.organization.id,
        company_id=company.id,
        code=code,
        name=payload.name.strip(),
        component_type=payload.component_type,
        calculation_basis=payload.calculation_basis,
        is_basic=payload.is_basic,
        is_pf_wage=payload.is_pf_wage,
        is_esi_wage=payload.is_esi_wage,
        is_taxable=payload.is_taxable,
        default_rate_or_amount=_q4(payload.default_rate_or_amount),
        ledger_id=payload.ledger_id,
    )
    db.add(comp)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.component.created",
        entity_type="pay_component",
        entity_id=str(comp.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": comp.code, "type": comp.component_type},
    )
    db.commit()
    return PayComponentResponse(
        id=comp.id,
        company_id=comp.company_id,
        code=comp.code,
        name=comp.name,
        component_type=comp.component_type,  # type: ignore[arg-type]
        calculation_basis=comp.calculation_basis,  # type: ignore[arg-type]
        is_basic=comp.is_basic,
        is_pf_wage=comp.is_pf_wage,
        is_esi_wage=comp.is_esi_wage,
        is_taxable=comp.is_taxable,
        default_rate_or_amount=str(_q4(comp.default_rate_or_amount)),
        ledger_id=comp.ledger_id,
        is_active=comp.is_active,
    )


def list_pay_components(db: Session, *, ctx: TenantContext, company: Company) -> list[PayComponentResponse]:
    comps = list(
        db.scalars(
            select(PayComponent)
            .where(PayComponent.organization_id == ctx.organization.id, PayComponent.company_id == company.id)
            .order_by(PayComponent.component_type.asc(), PayComponent.code.asc())
        ).all()
    )
    return [
        PayComponentResponse(
            id=c.id,
            company_id=c.company_id,
            code=c.code,
            name=c.name,
            component_type=c.component_type,  # type: ignore[arg-type]
            calculation_basis=c.calculation_basis,  # type: ignore[arg-type]
            is_basic=c.is_basic,
            is_pf_wage=c.is_pf_wage,
            is_esi_wage=c.is_esi_wage,
            is_taxable=c.is_taxable,
            default_rate_or_amount=str(_q4(c.default_rate_or_amount)),
            ledger_id=c.ledger_id,
            is_active=c.is_active,
        )
        for c in comps
    ]


def create_statutory_rule(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: PayrollStatutoryRuleCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> PayrollStatutoryRuleResponse:
    code = payload.rule_code.strip().upper()
    if db.scalar(
        select(PayrollStatutoryRule.id).where(
            PayrollStatutoryRule.company_id == company.id,
            PayrollStatutoryRule.rule_code == code,
            PayrollStatutoryRule.version == payload.version,
        )
    ):
        raise AppError(
            code="DUPLICATE_STATUTORY_RULE",
            message=f"Statutory rule '{code}' v{payload.version} already exists.",
            status_code=409,
        )
    _validate_ledger(db, company_id=company.id, ledger_id=payload.liability_ledger_id, label=code)

    slabs_data = [
        {
            "min_amount": str(s.min_amount),
            "max_amount": str(s.max_amount) if s.max_amount is not None else None,
            "rate_percent": str(s.rate_percent),
            "fixed_amount": str(s.fixed_amount),
        }
        for s in payload.slabs
    ]
    rule = PayrollStatutoryRule(
        organization_id=ctx.organization.id,
        company_id=company.id,
        rule_code=code,
        name=payload.name.strip(),
        statutory_type=payload.statutory_type,
        version=payload.version,
        state_code=payload.state_code.upper() if payload.state_code else None,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        employee_rate_percent=_q4(payload.employee_rate_percent),
        employer_rate_percent=_q4(payload.employer_rate_percent),
        wage_ceiling=_q4(payload.wage_ceiling) if payload.wage_ceiling is not None else None,
        min_gross_threshold=_q4(payload.min_gross_threshold) if payload.min_gross_threshold is not None else None,
        max_gross_threshold=_q4(payload.max_gross_threshold) if payload.max_gross_threshold is not None else None,
        fixed_employee_amount=_q4(payload.fixed_employee_amount),
        fixed_employer_amount=_q4(payload.fixed_employer_amount),
        slabs_json=json.dumps(slabs_data) if slabs_data else None,
        liability_ledger_id=payload.liability_ledger_id,
        verification_status=payload.verification_status,
        official_reference=payload.official_reference,
    )
    db.add(rule)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.statutory_rule.created",
        entity_type="payroll_statutory_rule",
        entity_id=str(rule.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"rule_code": rule.rule_code, "type": rule.statutory_type, "version": rule.version},
    )
    db.commit()
    return _to_stat_rule_response(rule)


def _to_stat_rule_response(r: PayrollStatutoryRule) -> PayrollStatutoryRuleResponse:
    raw_slabs = json.loads(r.slabs_json) if r.slabs_json else []
    slabs = [StatutorySlabInput(**s) for s in raw_slabs]
    return PayrollStatutoryRuleResponse(
        id=r.id,
        company_id=r.company_id,
        rule_code=r.rule_code,
        name=r.name,
        statutory_type=r.statutory_type,  # type: ignore[arg-type]
        version=r.version,
        state_code=r.state_code,
        effective_from=r.effective_from,
        effective_to=r.effective_to,
        employee_rate_percent=str(_q4(r.employee_rate_percent)),
        employer_rate_percent=str(_q4(r.employer_rate_percent)),
        wage_ceiling=str(_q4(r.wage_ceiling)) if r.wage_ceiling is not None else None,
        min_gross_threshold=str(_q4(r.min_gross_threshold)) if r.min_gross_threshold is not None else None,
        max_gross_threshold=str(_q4(r.max_gross_threshold)) if r.max_gross_threshold is not None else None,
        fixed_employee_amount=str(_q4(r.fixed_employee_amount)),
        fixed_employer_amount=str(_q4(r.fixed_employer_amount)),
        slabs=slabs,
        liability_ledger_id=r.liability_ledger_id,
        verification_status=r.verification_status,  # type: ignore[arg-type]
        official_reference=r.official_reference,
        is_active=r.is_active,
        compliance_notice=PAYROLL_COMPLIANCE_NOTICE,
    )


def list_statutory_rules(db: Session, *, ctx: TenantContext, company: Company) -> list[PayrollStatutoryRuleResponse]:
    rules = list(
        db.scalars(
            select(PayrollStatutoryRule)
            .where(PayrollStatutoryRule.organization_id == ctx.organization.id, PayrollStatutoryRule.company_id == company.id)
            .order_by(PayrollStatutoryRule.statutory_type.asc(), PayrollStatutoryRule.effective_from.desc())
        ).all()
    )
    return [_to_stat_rule_response(r) for r in rules]


def create_salary_structure(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: SalaryStructureCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> SalaryStructureResponse:
    code = payload.code.strip().upper()
    if db.scalar(select(SalaryStructure.id).where(SalaryStructure.company_id == company.id, SalaryStructure.code == code)):
        raise AppError(code="DUPLICATE_SALARY_STRUCTURE", message=f"Salary structure '{code}' already exists.", status_code=409)

    struct = SalaryStructure(
        organization_id=ctx.organization.id,
        company_id=company.id,
        code=code,
        name=payload.name.strip(),
        description=payload.description,
    )
    db.add(struct)
    db.flush()

    for idx, ln in enumerate(payload.lines, start=1):
        comp = db.scalar(select(PayComponent).where(PayComponent.id == ln.component_id, PayComponent.company_id == company.id))
        if comp is None:
            raise AppError(code="PAY_COMPONENT_NOT_FOUND", message="Pay component not found.", status_code=404)
        db.add(
            SalaryStructureLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                structure_id=struct.id,
                line_number=idx,
                component_id=comp.id,
                amount_or_percent=_q4(ln.amount_or_percent),
            )
        )

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.structure.created",
        entity_type="salary_structure",
        entity_id=str(struct.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": struct.code},
    )
    db.commit()
    return list_salary_structures(db, ctx=ctx, company=company, structure_id=struct.id)[0]


def list_salary_structures(
    db: Session, *, ctx: TenantContext, company: Company, structure_id: uuid.UUID | None = None
) -> list[SalaryStructureResponse]:
    stmt = (
        select(SalaryStructure)
        .options(joinedload(SalaryStructure.lines))
        .where(SalaryStructure.organization_id == ctx.organization.id, SalaryStructure.company_id == company.id)
        .order_by(SalaryStructure.code.asc())
    )
    if structure_id is not None:
        stmt = stmt.where(SalaryStructure.id == structure_id)
    structs = list(db.scalars(stmt).unique().all())
    comps = {c.id: c for c in db.scalars(select(PayComponent).where(PayComponent.company_id == company.id)).all()}
    return [
        SalaryStructureResponse(
            id=s.id,
            company_id=s.company_id,
            code=s.code,
            name=s.name,
            description=s.description,
            is_active=s.is_active,
            lines=[
                SalaryStructureLineResponse(
                    id=ln.id,
                    line_number=ln.line_number,
                    component_id=ln.component_id,
                    component_code=comps[ln.component_id].code,
                    component_name=comps[ln.component_id].name,
                    component_type=comps[ln.component_id].component_type,  # type: ignore[arg-type]
                    calculation_basis=comps[ln.component_id].calculation_basis,  # type: ignore[arg-type]
                    amount_or_percent=str(_q4(ln.amount_or_percent)),
                )
                for ln in s.lines
                if ln.component_id in comps
            ],
        )
        for s in structs
    ]


def assign_employee_salary(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: EmployeeSalaryAssignRequest,
    request_id: str | None,
    ip_address: str | None,
) -> EmployeeSalaryAssignmentResponse:
    emp = db.scalar(select(Employee).where(Employee.id == payload.employee_id, Employee.company_id == company.id))
    if emp is None:
        raise AppError(code="EMPLOYEE_NOT_FOUND", message="Employee not found.", status_code=404)
    struct = db.scalar(
        select(SalaryStructure).where(SalaryStructure.id == payload.structure_id, SalaryStructure.company_id == company.id)
    )
    if struct is None:
        raise AppError(code="SALARY_STRUCTURE_NOT_FOUND", message="Salary structure not found.", status_code=404)

    assign = EmployeeSalaryAssignment(
        organization_id=ctx.organization.id,
        company_id=company.id,
        employee_id=emp.id,
        structure_id=struct.id,
        effective_from=payload.effective_from,
        monthly_base_amount=_q4(payload.monthly_base_amount),
    )
    db.add(assign)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.salary_assigned",
        entity_type="employee_salary_assignment",
        entity_id=str(assign.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"employee_code": emp.employee_code, "monthly_base": str(assign.monthly_base_amount)},
    )
    db.commit()
    return EmployeeSalaryAssignmentResponse(
        id=assign.id,
        employee_id=emp.id,
        employee_code=emp.employee_code,
        employee_name=emp.full_name,
        structure_id=struct.id,
        structure_code=struct.code,
        effective_from=assign.effective_from,
        monthly_base_amount=str(_q4(assign.monthly_base_amount)),
    )


def list_employee_salary_assignments(
    db: Session, *, ctx: TenantContext, company: Company
) -> list[EmployeeSalaryAssignmentResponse]:
    rows = list(
        db.scalars(
            select(EmployeeSalaryAssignment)
            .where(EmployeeSalaryAssignment.company_id == company.id)
            .order_by(EmployeeSalaryAssignment.effective_from.desc())
        ).all()
    )
    emps = {e.id: e for e in db.scalars(select(Employee).where(Employee.company_id == company.id)).all()}
    structs = {s.id: s for s in db.scalars(select(SalaryStructure).where(SalaryStructure.company_id == company.id)).all()}
    return [
        EmployeeSalaryAssignmentResponse(
            id=r.id,
            employee_id=r.employee_id,
            employee_code=emps[r.employee_id].employee_code,
            employee_name=emps[r.employee_id].full_name,
            structure_id=r.structure_id,
            structure_code=structs[r.structure_id].code,
            effective_from=r.effective_from,
            monthly_base_amount=str(_q4(r.monthly_base_amount)),
        )
        for r in rows
        if r.employee_id in emps and r.structure_id in structs
    ]


def create_leave_type(
    db: Session, *, ctx: TenantContext, company: Company, payload: LeaveTypeCreateRequest
) -> LeaveType:
    code = payload.code.strip().upper()
    if db.scalar(select(LeaveType.id).where(LeaveType.company_id == company.id, LeaveType.code == code)):
        raise AppError(code="DUPLICATE_LEAVE_TYPE", message=f"Leave type '{code}' already exists.", status_code=409)
    lt = LeaveType(
        organization_id=ctx.organization.id,
        company_id=company.id,
        code=code,
        name=payload.name.strip(),
        is_paid=payload.is_paid,
        annual_quota_days=payload.annual_quota_days,
    )
    db.add(lt)
    db.commit()
    db.refresh(lt)
    return lt


def list_leave_types(db: Session, *, ctx: TenantContext, company: Company) -> list[LeaveType]:
    return list(
        db.scalars(
            select(LeaveType).where(LeaveType.company_id == company.id).order_by(LeaveType.code.asc())
        ).all()
    )


def create_leave_request(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: LeaveRequestCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> LeaveRequestResponse:
    emp = db.scalar(select(Employee).where(Employee.id == payload.employee_id, Employee.company_id == company.id))
    if emp is None:
        raise AppError(code="EMPLOYEE_NOT_FOUND", message="Employee not found.", status_code=404)
    lt = db.scalar(select(LeaveType).where(LeaveType.id == payload.leave_type_id, LeaveType.company_id == company.id))
    if lt is None:
        raise AppError(code="LEAVE_TYPE_NOT_FOUND", message="Leave type not found.", status_code=404)

    lr = LeaveRequest(
        organization_id=ctx.organization.id,
        company_id=company.id,
        employee_id=emp.id,
        leave_type_id=lt.id,
        from_date=payload.from_date,
        to_date=payload.to_date,
        days_count=payload.days_count,
        reason=payload.reason,
        status="PENDING",
    )
    db.add(lr)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.leave.requested",
        entity_type="leave_request",
        entity_id=str(lr.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"employee_code": emp.employee_code, "days": str(lr.days_count)},
    )
    db.commit()
    return LeaveRequestResponse(
        id=lr.id,
        employee_id=emp.id,
        employee_code=emp.employee_code,
        employee_name=emp.full_name,
        leave_type_id=lt.id,
        leave_type_code=lt.code,
        leave_type_name=lt.name,
        is_paid=lt.is_paid,
        from_date=lr.from_date,
        to_date=lr.to_date,
        days_count=str(lr.days_count),
        reason=lr.reason,
        status=lr.status,  # type: ignore[arg-type]
    )


def decide_leave_request(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    request_id_param: uuid.UUID,
    approve: bool,
    request_id: str | None,
    ip_address: str | None,
) -> LeaveRequestResponse:
    lr = db.scalar(select(LeaveRequest).where(LeaveRequest.id == request_id_param, LeaveRequest.company_id == company.id))
    if lr is None:
        raise AppError(code="LEAVE_REQUEST_NOT_FOUND", message="Leave request not found.", status_code=404)
    if lr.status != "PENDING":
        raise AppError(code="INVALID_LEAVE_STATE", message=f"Leave request is already {lr.status}.", status_code=409)

    lr.status = "APPROVED" if approve else "REJECTED"
    lr.reviewed_by_user_id = ctx.user.id
    lr.reviewed_at = utcnow()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.leave.approved" if approve else "payroll.leave.rejected",
        entity_type="leave_request",
        entity_id=str(lr.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"status": lr.status},
    )
    db.commit()
    emp = db.get(Employee, lr.employee_id)
    lt = db.get(LeaveType, lr.leave_type_id)
    assert emp is not None and lt is not None
    return LeaveRequestResponse(
        id=lr.id,
        employee_id=emp.id,
        employee_code=emp.employee_code,
        employee_name=emp.full_name,
        leave_type_id=lt.id,
        leave_type_code=lt.code,
        leave_type_name=lt.name,
        is_paid=lt.is_paid,
        from_date=lr.from_date,
        to_date=lr.to_date,
        days_count=str(lr.days_count),
        reason=lr.reason,
        status=lr.status,  # type: ignore[arg-type]
    )


def list_leave_requests(db: Session, *, ctx: TenantContext, company: Company) -> list[LeaveRequestResponse]:
    reqs = list(
        db.scalars(
            select(LeaveRequest).where(LeaveRequest.company_id == company.id).order_by(LeaveRequest.from_date.desc())
        ).all()
    )
    emps = {e.id: e for e in db.scalars(select(Employee).where(Employee.company_id == company.id)).all()}
    lts = {l.id: l for l in db.scalars(select(LeaveType).where(LeaveType.company_id == company.id)).all()}
    return [
        LeaveRequestResponse(
            id=r.id,
            employee_id=r.employee_id,
            employee_code=emps[r.employee_id].employee_code,
            employee_name=emps[r.employee_id].full_name,
            leave_type_id=r.leave_type_id,
            leave_type_code=lts[r.leave_type_id].code,
            leave_type_name=lts[r.leave_type_id].name,
            is_paid=lts[r.leave_type_id].is_paid,
            from_date=r.from_date,
            to_date=r.to_date,
            days_count=str(r.days_count),
            reason=r.reason,
            status=r.status,  # type: ignore[arg-type]
        )
        for r in reqs
        if r.employee_id in emps and r.leave_type_id in lts
    ]


def record_attendance_batch(
    db: Session, *, ctx: TenantContext, company: Company, payload: AttendanceBatchRequest
) -> list[AttendanceEntryResponse]:
    emps = {e.id: e for e in db.scalars(select(Employee).where(Employee.company_id == company.id)).all()}
    saved: list[AttendanceEntry] = []
    for item in payload.entries:
        if item.employee_id not in emps:
            raise AppError(code="EMPLOYEE_NOT_FOUND", message="Employee not found in company.", status_code=404)
        existing = db.scalar(
            select(AttendanceEntry).where(
                AttendanceEntry.company_id == company.id,
                AttendanceEntry.employee_id == item.employee_id,
                AttendanceEntry.attendance_date == item.attendance_date,
            )
        )
        if existing is None:
            existing = AttendanceEntry(
                organization_id=ctx.organization.id,
                company_id=company.id,
                employee_id=item.employee_id,
                attendance_date=item.attendance_date,
            )
            db.add(existing)
        existing.status = item.status
        existing.overtime_hours = item.overtime_hours
        existing.notes = item.notes
        db.flush()
        saved.append(existing)
    db.commit()
    return [
        AttendanceEntryResponse(
            id=e.id,
            employee_id=e.employee_id,
            employee_code=emps[e.employee_id].employee_code,
            employee_name=emps[e.employee_id].full_name,
            attendance_date=e.attendance_date,
            status=e.status,  # type: ignore[arg-type]
            overtime_hours=str(e.overtime_hours),
            notes=e.notes,
        )
        for e in saved
    ]


def list_attendance(
    db: Session, *, ctx: TenantContext, company: Company, from_date: date | None = None, to_date: date | None = None
) -> list[AttendanceEntryResponse]:
    stmt = (
        select(AttendanceEntry)
        .where(AttendanceEntry.company_id == company.id)
        .order_by(AttendanceEntry.attendance_date.desc())
    )
    if from_date:
        stmt = stmt.where(AttendanceEntry.attendance_date >= from_date)
    if to_date:
        stmt = stmt.where(AttendanceEntry.attendance_date <= to_date)
    rows = list(db.scalars(stmt).all())
    emps = {e.id: e for e in db.scalars(select(Employee).where(Employee.company_id == company.id)).all()}
    return [
        AttendanceEntryResponse(
            id=r.id,
            employee_id=r.employee_id,
            employee_code=emps[r.employee_id].employee_code,
            employee_name=emps[r.employee_id].full_name,
            attendance_date=r.attendance_date,
            status=r.status,  # type: ignore[arg-type]
            overtime_hours=str(r.overtime_hours),
            notes=r.notes,
        )
        for r in rows
        if r.employee_id in emps
    ]


def _match_statutory_rule(
    rules: list[PayrollStatutoryRule], *, stat_type: str, pay_date: date, state_code: str | None
) -> PayrollStatutoryRule | None:
    candidates = [
        r
        for r in rules
        if r.is_active
        and r.statutory_type == stat_type
        and r.effective_from <= pay_date
        and (r.effective_to is None or r.effective_to >= pay_date)
        and (r.state_code is None or (state_code is not None and r.state_code.upper() == state_code.upper()))
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda r: (1 if r.state_code else 0, r.effective_from, r.version), reverse=True)
    return candidates[0]


def _evaluate_rule_amounts(
    rule: PayrollStatutoryRule | None, *, wage_base: Decimal, gross_earnings: Decimal
) -> tuple[Decimal, Decimal, bool]:
    """Return (employee_amount, employer_amount, unverified_warning)."""
    if rule is None:
        return Decimal("0.0000"), Decimal("0.0000"), False
    if rule.min_gross_threshold is not None and gross_earnings < rule.min_gross_threshold:
        return Decimal("0.0000"), Decimal("0.0000"), False
    if rule.max_gross_threshold is not None and gross_earnings > rule.max_gross_threshold:
        return Decimal("0.0000"), Decimal("0.0000"), False

    capped_base = min(wage_base, rule.wage_ceiling) if rule.wage_ceiling is not None else wage_base
    emp_amt = Decimal("0.0000")
    empr_amt = Decimal("0.0000")

    slabs = json.loads(rule.slabs_json) if rule.slabs_json else []
    if slabs:
        matched_slab = None
        for s in slabs:
            s_min = Decimal(str(s["min_amount"]))
            s_max = Decimal(str(s["max_amount"])) if s.get("max_amount") is not None else None
            if capped_base >= s_min and (s_max is None or capped_base <= s_max):
                matched_slab = s
                break
        if matched_slab:
            emp_amt = _q2(
                Decimal(str(matched_slab.get("fixed_amount", "0")))
                + (capped_base * Decimal(str(matched_slab.get("rate_percent", "0"))) / Decimal("100"))
            ).quantize(Decimal("0.0001"))
    else:
        emp_amt = _q2(
            rule.fixed_employee_amount + (capped_base * rule.employee_rate_percent / Decimal("100"))
        ).quantize(Decimal("0.0001"))

    empr_amt = _q2(
        rule.fixed_employer_amount + (capped_base * rule.employer_rate_percent / Decimal("100"))
    ).quantize(Decimal("0.0001"))

    unverified = rule.verification_status != "USER_VERIFIED"
    return emp_amt, empr_amt, unverified


def create_and_calculate_payroll_run(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: PayrollRunCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> PayrollRunResponse:
    if payload.pay_period_end < payload.pay_period_start:
        raise AppError(code="INVALID_PERIOD", message="pay_period_end must be >= pay_period_start.", status_code=422)

    fy = _resolve_fy(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=payload.financial_year_id,
        session_fy_id=ctx.session.active_financial_year_id,
        on_date=payload.posting_date,
    )
    if fy.status != "OPEN":
        raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"FY '{fy.label}' is {fy.status}.", status_code=409)

    emp_stmt = select(Employee).where(
        Employee.organization_id == ctx.organization.id,
        Employee.company_id == company.id,
        Employee.employment_status == "ACTIVE",
    )
    if payload.employee_ids:
        emp_stmt = emp_stmt.where(Employee.id.in_(payload.employee_ids))
    employees = list(db.scalars(emp_stmt.order_by(Employee.employee_code.asc())).all())
    if not employees:
        raise AppError(code="NO_ACTIVE_EMPLOYEES", message="No active employees matched for payroll run.", status_code=422)

    depts = {d.id: d for d in db.scalars(select(PayrollDepartment).where(PayrollDepartment.company_id == company.id)).all()}
    comps = {c.id: c for c in db.scalars(select(PayComponent).where(PayComponent.company_id == company.id)).all()}
    structs = {
        s.id: s
        for s in db.scalars(
            select(SalaryStructure).options(joinedload(SalaryStructure.lines)).where(SalaryStructure.company_id == company.id)
        )
        .unique()
        .all()
    }
    assignments = list(
        db.scalars(
            select(EmployeeSalaryAssignment)
            .where(
                EmployeeSalaryAssignment.company_id == company.id,
                EmployeeSalaryAssignment.effective_from <= payload.pay_period_end,
                EmployeeSalaryAssignment.is_active.is_(True),
            )
            .order_by(EmployeeSalaryAssignment.effective_from.desc())
        ).all()
    )
    assign_by_emp: dict[uuid.UUID, EmployeeSalaryAssignment] = {}
    for a in assignments:
        if a.employee_id not in assign_by_emp:
            assign_by_emp[a.employee_id] = a

    rules = list(db.scalars(select(PayrollStatutoryRule).where(PayrollStatutoryRule.company_id == company.id)).all())
    attendance_rows = list(
        db.scalars(
            select(AttendanceEntry).where(
                AttendanceEntry.company_id == company.id,
                AttendanceEntry.attendance_date >= payload.pay_period_start,
                AttendanceEntry.attendance_date <= payload.pay_period_end,
            )
        ).all()
    )
    unpaid_leaves = list(
        db.execute(
            select(LeaveRequest.employee_id, LeaveRequest.from_date, LeaveRequest.to_date, LeaveRequest.days_count)
            .join(LeaveType, LeaveRequest.leave_type_id == LeaveType.id)
            .where(
                LeaveRequest.company_id == company.id,
                LeaveRequest.status == "APPROVED",
                LeaveType.is_paid.is_(False),
                LeaveRequest.from_date <= payload.pay_period_end,
                LeaveRequest.to_date >= payload.pay_period_start,
            )
        ).all()
    )

    overrides = {ov.employee_id: ov for ov in payload.overrides}
    calendar_days = Decimal((payload.pay_period_end - payload.pay_period_start).days + 1)

    run_cnt = db.scalar(
        select(func.count(PayrollRun.id)).where(
            PayrollRun.company_id == company.id, PayrollRun.financial_year_id == fy.id
        )
    )
    run_idx = int(run_cnt or 0) + 1
    run_number = f"PAY-{fy.start_date.strftime('%y')}-{fy.end_date.strftime('%y')}-{run_idx:05d}"

    run = PayrollRun(
        organization_id=ctx.organization.id,
        company_id=company.id,
        financial_year_id=fy.id,
        run_number=run_number,
        pay_period_start=payload.pay_period_start,
        pay_period_end=payload.pay_period_end,
        posting_date=payload.posting_date,
        status="CALCULATED",
        notes=payload.notes,
        created_by_user_id=ctx.user.id,
    )
    db.add(run)
    db.flush()

    tot_gross = Decimal("0.0000")
    tot_ded = Decimal("0.0000")
    tot_net = Decimal("0.0000")
    tot_empr = Decimal("0.0000")
    warnings_set: set[str] = set()

    for emp_idx, emp in enumerate(employees, start=1):
        assign = assign_by_emp.get(emp.id)
        if assign is None:
            raise AppError(
                code="SALARY_NOT_ASSIGNED",
                message=f"Employee '{emp.employee_code} - {emp.full_name}' has no active salary assignment effective by {payload.pay_period_end}.",
                status_code=422,
            )
        struct = structs[assign.structure_id]

        # Attendance LOP & OT aggregation
        emp_att = [att for att in attendance_rows if att.employee_id == emp.id]
        att_lop = Decimal("0.00")
        ot_hours = Decimal("0.00")
        logged_dates: set[date] = set()
        for att in emp_att:
            logged_dates.add(att.attendance_date)
            ot_hours += att.overtime_hours
            if att.status in ("ABSENT", "UNPAID_LEAVE"):
                att_lop += Decimal("1.00")
            elif att.status == "HALF_DAY":
                att_lop += Decimal("0.50")

        leave_lop = Decimal("0.00")
        for l_emp_id, lf, lt, _dc in unpaid_leaves:
            if l_emp_id != emp.id:
                continue
            cur = max(lf, payload.pay_period_start)
            end = min(lt, payload.pay_period_end)
            while cur <= end:
                if cur not in logged_dates:
                    leave_lop += Decimal("1.00")
                cur += timedelta(days=1)

        ov = overrides.get(emp.id) or PayrollEmployeeOverrideInput(employee_id=emp.id)
        total_lop = min(calendar_days, att_lop + leave_lop + ov.extra_lop_days)
        payable_days = max(Decimal("0.00"), calendar_days - total_lop)
        proration = (payable_days / calendar_days) if calendar_days > 0 else Decimal("1")

        # Determine Basic Amount first so PERCENT_OF_BASIC lines work cleanly
        base_monthly = assign.monthly_base_amount
        basic_earned = Decimal("0.0000")
        for ln in struct.lines:
            c = comps[ln.component_id]
            if c.is_basic:
                full_val = ln.amount_or_percent if ln.amount_or_percent > 0 else base_monthly
                basic_earned = _q2(full_val * proration if c.calculation_basis != "FIXED" else full_val).quantize(Decimal("0.0001"))
                break
        if basic_earned == Decimal("0.0000"):
            basic_earned = _q2(base_monthly * proration).quantize(Decimal("0.0001"))

        breakdown: list[dict[str, object]] = []
        gross = Decimal("0.0000")
        pf_wages = Decimal("0.0000")
        esi_wages = Decimal("0.0000")
        taxable_gross = Decimal("0.0000")
        other_ded = _q4(ov.extra_other_deduction)

        for ln in struct.lines:
            c = comps[ln.component_id]
            if c.calculation_basis == "FIXED":
                amt = ln.amount_or_percent if ln.amount_or_percent > 0 else c.default_rate_or_amount
            elif c.calculation_basis == "PERCENT_OF_BASIC":
                amt = basic_earned * ln.amount_or_percent / Decimal("100")
            else:
                base_val = base_monthly if (c.is_basic and ln.amount_or_percent == 0) else (ln.amount_or_percent if ln.amount_or_percent > 0 else c.default_rate_or_amount)
                amt = base_val * proration
            amt = _q2(amt).quantize(Decimal("0.0001"))

            if c.component_type == "EARNING":
                gross = _q4(gross + amt)
                if c.is_pf_wage:
                    pf_wages = _q4(pf_wages + amt)
                if c.is_esi_wage:
                    esi_wages = _q4(esi_wages + amt)
                if c.is_taxable:
                    taxable_gross = _q4(taxable_gross + amt)
                breakdown.append({"component_code": c.code, "component_name": c.name, "component_type": "EARNING", "amount": str(amt)})
            elif c.component_type == "DEDUCTION":
                other_ded = _q4(other_ded + amt)
                breakdown.append({"component_code": c.code, "component_name": c.name, "component_type": "DEDUCTION", "amount": str(amt)})

        if ov.overtime_pay > 0:
            ot_amt = _q4(ov.overtime_pay)
            gross = _q4(gross + ot_amt)
            esi_wages = _q4(esi_wages + ot_amt)
            taxable_gross = _q4(taxable_gross + ot_amt)
            breakdown.append({"component_code": "OT_PAY", "component_name": "Overtime Pay", "component_type": "EARNING", "amount": str(ot_amt)})
        if ov.bonus_amount > 0:
            b_amt = _q4(ov.bonus_amount)
            gross = _q4(gross + b_amt)
            taxable_gross = _q4(taxable_gross + b_amt)
            breakdown.append({"component_code": "BONUS", "component_name": "Performance Bonus", "component_type": "EARNING", "amount": str(b_amt)})
        if ov.extra_other_deduction > 0:
            breakdown.append({"component_code": "ADV_REC", "component_name": "Advance / Other Deduction", "component_type": "DEDUCTION", "amount": str(_q4(ov.extra_other_deduction))})

        if pf_wages == Decimal("0.0000"):
            pf_wages = basic_earned
        if esi_wages == Decimal("0.0000"):
            esi_wages = gross

        # Evaluate configurable Indian Statutory Deduction rules
        pf_emp, pf_empr, pf_unv = (
            _evaluate_rule_amounts(
                _match_statutory_rule(rules, stat_type="EPF", pay_date=payload.pay_period_end, state_code=emp.state_code),
                wage_base=pf_wages,
                gross_earnings=gross,
            )
            if emp.pf_applicable
            else (Decimal("0.0000"), Decimal("0.0000"), False)
        )
        esi_emp, esi_empr, esi_unv = (
            _evaluate_rule_amounts(
                _match_statutory_rule(rules, stat_type="ESI", pay_date=payload.pay_period_end, state_code=emp.state_code),
                wage_base=esi_wages,
                gross_earnings=gross,
            )
            if emp.esi_applicable
            else (Decimal("0.0000"), Decimal("0.0000"), False)
        )
        pt_emp, _, pt_unv = (
            _evaluate_rule_amounts(
                _match_statutory_rule(rules, stat_type="PT", pay_date=payload.pay_period_end, state_code=emp.state_code),
                wage_base=gross,
                gross_earnings=gross,
            )
            if emp.pt_applicable
            else (Decimal("0.0000"), Decimal("0.0000"), False)
        )
        if ov.manual_tds_override is not None:
            tds_emp = _q4(ov.manual_tds_override)
            tds_unv = False
        elif emp.tds_applicable:
            tds_emp, _, tds_unv = _evaluate_rule_amounts(
                _match_statutory_rule(rules, stat_type="TDS_SALARY", pay_date=payload.pay_period_end, state_code=emp.state_code),
                wage_base=taxable_gross,
                gross_earnings=gross,
            )
        else:
            tds_emp, tds_unv = Decimal("0.0000"), False

        if any((pf_unv, esi_unv, pt_unv, tds_unv)):
            warnings_set.add("STATUTORY_RULES_UNVERIFIED_EXTERNAL_CHECK_REQUIRED")

        for scode, sname, samt in (
            ("PF_EMP", "Provident Fund (Employee)", pf_emp),
            ("ESI_EMP", "ESI (Employee)", esi_emp),
            ("PROF_TAX", "Professional Tax (PT)", pt_emp),
            ("TDS_192", "TDS on Salary (Sec 192)", tds_emp),
        ):
            if samt > 0:
                breakdown.append({"component_code": scode, "component_name": sname, "component_type": "DEDUCTION", "amount": str(samt)})
        for scode, sname, samt in (
            ("PF_EMPR", "Provident Fund (Employer)", pf_empr),
            ("ESI_EMPR", "ESI (Employer)", esi_empr),
        ):
            if samt > 0:
                breakdown.append({"component_code": scode, "component_name": sname, "component_type": "EMPLOYER_CONTRIBUTION", "amount": str(samt)})

        total_emp_ded = _q4(pf_emp + esi_emp + pt_emp + tds_emp + other_ded)
        net_pay = _q4(gross - total_emp_ded)
        if net_pay < 0:
            raise AppError(
                code="NEGATIVE_NET_PAY",
                message=f"Calculated net pay is negative for '{emp.employee_code}' ({net_pay}).",
                status_code=422,
            )
        empr_total = _q4(pf_empr + esi_empr)

        dept = depts.get(emp.department_id) if emp.department_id else None
        cc_id = emp.cost_centre_id or (dept.cost_centre_id if dept else None)
        payslip_number = f"PS-{fy.start_date.strftime('%y')}{fy.end_date.strftime('%y')}-{run_idx:03d}-{emp_idx:04d}"

        db.add(
            PayrollRunLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                payroll_run_id=run.id,
                employee_id=emp.id,
                cost_centre_id=cc_id,
                payslip_number=payslip_number,
                calendar_days=calendar_days,
                payable_days=payable_days,
                lop_days=total_lop,
                overtime_hours=ot_hours,
                gross_earnings=gross,
                pf_employee=pf_emp,
                pf_employer=pf_empr,
                esi_employee=esi_emp,
                esi_employer=esi_empr,
                pt_amount=pt_emp,
                tds_amount=tds_emp,
                other_deductions=other_ded,
                total_deductions=total_emp_ded,
                net_pay=net_pay,
                total_employer_contributions=empr_total,
                components_breakdown_json=json.dumps(breakdown),
            )
        )

        tot_gross = _q4(tot_gross + gross)
        tot_ded = _q4(tot_ded + total_emp_ded)
        tot_net = _q4(tot_net + net_pay)
        tot_empr = _q4(tot_empr + empr_total)

    run.total_gross_earnings = tot_gross
    run.total_employee_deductions = tot_ded
    run.total_net_pay = tot_net
    run.total_employer_contributions = tot_empr

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.run.calculated",
        entity_type="payroll_run",
        entity_id=str(run.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"run_number": run_number, "net_pay": str(tot_net)},
    )
    db.commit()
    return _load_run_response(db, ctx=ctx, company=company, run_id=run.id, warnings=sorted(warnings_set))


def approve_payroll_run(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    run_id: uuid.UUID,
    request_id: str | None,
    ip_address: str | None,
) -> PayrollRunResponse:
    run = db.scalar(select(PayrollRun).where(PayrollRun.id == run_id, PayrollRun.company_id == company.id))
    if run is None:
        raise AppError(code="PAYROLL_RUN_NOT_FOUND", message="Payroll run not found.", status_code=404)
    if run.status != "CALCULATED":
        raise AppError(code="INVALID_PAYROLL_TRANSITION", message=f"Payroll run is {run.status}.", status_code=409)
    run.status = "APPROVED"
    run.approved_by_user_id = ctx.user.id
    run.approved_at = utcnow()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="payroll.run.approved",
        entity_type="payroll_run",
        entity_id=str(run.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"run_number": run.run_number},
    )
    db.commit()
    return _load_run_response(db, ctx=ctx, company=company, run_id=run.id)


def post_payroll_run(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    run_id: uuid.UUID,
    request_id: str | None,
    ip_address: str | None,
) -> PayrollRunResponse:
    """Atomically post balanced GL Payroll Journal (grouped by Cost Centre) + create traceable PayrollLiabilities."""
    try:
        run = db.scalar(
            select(PayrollRun)
            .options(joinedload(PayrollRun.lines))
            .where(PayrollRun.id == run_id, PayrollRun.company_id == company.id)
        )
        if run is None:
            raise AppError(code="PAYROLL_RUN_NOT_FOUND", message="Payroll run not found.", status_code=404)
        if run.status not in ("CALCULATED", "APPROVED"):
            raise AppError(code="INVALID_PAYROLL_TRANSITION", message=f"Payroll run is already {run.status}.", status_code=409)

        fy = _resolve_fy(
            db,
            organization_id=ctx.organization.id,
            company=company,
            financial_year_id=run.financial_year_id,
            session_fy_id=ctx.session.active_financial_year_id,
            on_date=run.posting_date,
        )
        if fy.status != "OPEN":
            raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"FY '{fy.label}' is {fy.status}.", status_code=409)

        settings = get_or_init_payroll_settings(db, organization_id=ctx.organization.id, company=company)
        if settings.salary_expense_ledger_id is None or settings.salary_payable_ledger_id is None:
            raise AppError(
                code="PAYROLL_LEDGERS_REQUIRED",
                message="Configure Salary Expense and Salary Payable ledgers in Payroll Settings before posting.",
                status_code=422,
            )

        voucher_lines: list[VoucherLineInput] = []
        gross_by_cc: dict[uuid.UUID | None, Decimal] = defaultdict(lambda: Decimal("0.0000"))
        empr_by_cc: dict[uuid.UUID | None, Decimal] = defaultdict(lambda: Decimal("0.0000"))

        tot_pf = Decimal("0.0000")
        tot_esi = Decimal("0.0000")
        tot_pt = Decimal("0.0000")
        tot_tds = Decimal("0.0000")
        tot_other = Decimal("0.0000")
        tot_net = Decimal("0.0000")

        for ln in run.lines:
            gross_by_cc[ln.cost_centre_id] = _q4(gross_by_cc[ln.cost_centre_id] + ln.gross_earnings)
            empr_by_cc[ln.cost_centre_id] = _q4(empr_by_cc[ln.cost_centre_id] + ln.total_employer_contributions)
            tot_pf = _q4(tot_pf + ln.pf_employee + ln.pf_employer)
            tot_esi = _q4(tot_esi + ln.esi_employee + ln.esi_employer)
            tot_pt = _q4(tot_pt + ln.pt_amount)
            tot_tds = _q4(tot_tds + ln.tds_amount)
            tot_other = _q4(tot_other + ln.other_deductions)
            tot_net = _q4(tot_net + ln.net_pay)

        for cc_id, g_amt in gross_by_cc.items():
            if g_amt > 0:
                voucher_lines.append(
                    VoucherLineInput(
                        ledger_id=settings.salary_expense_ledger_id,
                        cost_centre_id=cc_id,
                        debit_amount=g_amt,
                        credit_amount=Decimal("0.0000"),
                        narration=f"Payroll Gross Salary ({run.run_number})",
                    )
                )

        empr_exp_lid = settings.employer_statutory_expense_ledger_id or settings.salary_expense_ledger_id
        for cc_id, e_amt in empr_by_cc.items():
            if e_amt > 0:
                voucher_lines.append(
                    VoucherLineInput(
                        ledger_id=empr_exp_lid,
                        cost_centre_id=cc_id,
                        debit_amount=e_amt,
                        credit_amount=Decimal("0.0000"),
                        narration=f"Employer Statutory Contributions ({run.run_number})",
                    )
                )

        liabilities_specs: list[tuple[str, uuid.UUID | None, Decimal]] = [
            ("NET_SALARY", settings.salary_payable_ledger_id, tot_net),
            ("EPF", settings.pf_payable_ledger_id, tot_pf),
            ("ESI", settings.esi_payable_ledger_id, tot_esi),
            ("PT", settings.pt_payable_ledger_id, tot_pt),
            ("TDS_SALARY", settings.tds_salary_payable_ledger_id, tot_tds),
            ("OTHER_DEDUCTION", settings.other_deduction_payable_ledger_id or settings.salary_payable_ledger_id, tot_other),
        ]

        payable_totals_by_ledger: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
        for l_type, lid, amt in liabilities_specs:
            if amt <= 0:
                continue
            if lid is None:
                raise AppError(
                    code="STATUTORY_PAYABLE_LEDGER_REQUIRED",
                    message=f"Configure payable ledger for '{l_type}' in Payroll Settings before posting.",
                    status_code=422,
                )
            payable_totals_by_ledger[lid] = _q4(payable_totals_by_ledger[lid] + amt)
            db.add(
                PayrollLiability(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    payroll_run_id=run.id,
                    liability_type=l_type,
                    ledger_id=lid,
                    assessed_amount=amt,
                    paid_amount=Decimal("0.0000"),
                    balance_due=amt,
                    status="OPEN",
                )
            )

        for lid, p_amt in payable_totals_by_ledger.items():
            voucher_lines.append(
                VoucherLineInput(
                    ledger_id=lid,
                    debit_amount=Decimal("0.0000"),
                    credit_amount=p_amt,
                    narration=f"Payroll Payable Accrued ({run.run_number})",
                )
            )

        draft_v = create_draft_voucher(
            db,
            ctx=ctx,
            company=company,
            payload=VoucherCreateRequest(
                financial_year_id=fy.id,
                voucher_type="JOURNAL",
                voucher_date=run.posting_date,
                posting_date=run.posting_date,
                currency_code=company.base_currency,
                exchange_rate=Decimal("1.000000"),
                reference_number=run.run_number,
                reference_date=run.posting_date,
                narration=f"Payroll Run {run.run_number} ({run.pay_period_start} to {run.pay_period_end})",
                lines=voucher_lines,
            ),
            request_id=request_id,
            ip_address=ip_address,
            auto_commit=False,
        )
        posted_v = post_voucher(
            db,
            ctx=ctx,
            company=company,
            voucher_id=draft_v.id,
            idempotency_key=f"payroll-run-{run.id}",
            request_id=request_id,
            ip_address=ip_address,
            auto_commit=False,
        )

        run.voucher_id = posted_v.id
        run.status = "POSTED"
        run.posted_at = utcnow()
        if run.approved_by_user_id is None:
            run.approved_by_user_id = ctx.user.id
            run.approved_at = run.posted_at

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="payroll.run.posted",
            entity_type="payroll_run",
            entity_id=str(run.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"run_number": run.run_number, "voucher_id": str(posted_v.id)},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _load_run_response(db, ctx=ctx, company=company, run_id=run_id)


def pay_payroll_liability(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    liability_id: uuid.UUID,
    payload: PayrollLiabilityPayRequest,
    request_id: str | None,
    ip_address: str | None,
) -> PayrollRunResponse:
    """Pay Net Salary or Statutory Liability and post atomic GL PAYMENT Voucher."""
    try:
        liab = db.scalar(
            select(PayrollLiability).where(PayrollLiability.id == liability_id, PayrollLiability.company_id == company.id)
        )
        if liab is None:
            raise AppError(code="PAYROLL_LIABILITY_NOT_FOUND", message="Payroll liability not found.", status_code=404)
        if liab.status in ("PAID", "REVERSED"):
            raise AppError(code="LIABILITY_CLOSED", message=f"Liability is already {liab.status}.", status_code=409)
        amt = _q4(payload.amount)
        if amt > liab.balance_due:
            raise AppError(
                code="OVERPAYMENT_NOT_ALLOWED",
                message=f"Payment {amt} exceeds balance due {liab.balance_due}.",
                status_code=422,
            )

        run = db.get(PayrollRun, liab.payroll_run_id)
        assert run is not None
        fy = _resolve_fy(
            db,
            organization_id=ctx.organization.id,
            company=company,
            financial_year_id=run.financial_year_id,
            session_fy_id=ctx.session.active_financial_year_id,
            on_date=payload.payment_date,
        )
        if fy.status != "OPEN":
            raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"FY '{fy.label}' is {fy.status}.", status_code=409)

        settings = get_or_init_payroll_settings(db, organization_id=ctx.organization.id, company=company)
        bank_lid = payload.bank_ledger_id or settings.default_payment_bank_ledger_id
        if bank_lid is None:
            raise AppError(code="BANK_LEDGER_REQUIRED", message="Specify bank_ledger_id for payroll payment.", status_code=422)
        bank_led = db.scalar(
            select(Ledger).where(
                Ledger.id == bank_lid,
                Ledger.company_id == company.id,
                Ledger.ledger_type.in_(("BANK", "CASH")),
                Ledger.status == "ACTIVE",
            )
        )
        if bank_led is None:
            raise AppError(code="INVALID_BANK_LEDGER", message="Active Bank or Cash ledger required.", status_code=422)

        draft_v = create_draft_voucher(
            db,
            ctx=ctx,
            company=company,
            payload=VoucherCreateRequest(
                financial_year_id=fy.id,
                voucher_type="PAYMENT",
                voucher_date=payload.payment_date,
                posting_date=payload.payment_date,
                currency_code=company.base_currency,
                exchange_rate=Decimal("1.000000"),
                reference_number=payload.payment_reference or run.run_number,
                reference_date=payload.payment_date,
                narration=f"Payroll {liab.liability_type} Payment ({run.run_number})",
                lines=[
                    VoucherLineInput(
                        ledger_id=liab.ledger_id,
                        debit_amount=amt,
                        credit_amount=Decimal("0.0000"),
                    ),
                    VoucherLineInput(
                        ledger_id=bank_led.id,
                        debit_amount=Decimal("0.0000"),
                        credit_amount=amt,
                    ),
                ],
            ),
            request_id=request_id,
            ip_address=ip_address,
            auto_commit=False,
        )
        posted_v = post_voucher(
            db,
            ctx=ctx,
            company=company,
            voucher_id=draft_v.id,
            idempotency_key=f"payroll-pay-{liab.id}-{uuid.uuid4()}",
            request_id=request_id,
            ip_address=ip_address,
            auto_commit=False,
        )

        db.add(
            PayrollPaymentRecord(
                organization_id=ctx.organization.id,
                company_id=company.id,
                liability_id=liab.id,
                payment_date=payload.payment_date,
                bank_ledger_id=bank_led.id,
                amount_paid=amt,
                payment_reference=payload.payment_reference,
                voucher_id=posted_v.id,
                paid_by_user_id=ctx.user.id,
            )
        )
        liab.paid_amount = _q4(liab.paid_amount + amt)
        liab.balance_due = _q4(liab.assessed_amount - liab.paid_amount)
        liab.status = "PAID" if liab.balance_due == Decimal("0.0000") else "PARTIAL"

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="payroll.liability.paid",
            entity_type="payroll_liability",
            entity_id=str(liab.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"liability_type": liab.liability_type, "amount": str(amt), "voucher_id": str(posted_v.id)},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _load_run_response(db, ctx=ctx, company=company, run_id=liab.payroll_run_id)


def reverse_payroll_run(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    run_id: uuid.UUID,
    reason: str,
    request_id: str | None,
    ip_address: str | None,
) -> PayrollRunResponse:
    run = db.scalar(
        select(PayrollRun).options(joinedload(PayrollRun.liabilities)).where(PayrollRun.id == run_id, PayrollRun.company_id == company.id)
    )
    if run is None:
        raise AppError(code="PAYROLL_RUN_NOT_FOUND", message="Payroll run not found.", status_code=404)
    if run.status == "REVERSED":
        raise AppError(code="ALREADY_REVERSED", message="Payroll run is already reversed.", status_code=409)
    if any(l.paid_amount > 0 for l in run.liabilities):
        raise AppError(
            code="PAID_LIABILITY_LOCK",
            message="Cannot reverse payroll run after salary/statutory payments have been recorded.",
            status_code=409,
        )

    try:
        if run.voucher_id is not None:
            rev = reverse_voucher(
                db,
                ctx=ctx,
                company=company,
                voucher_id=run.voucher_id,
                reversal_date=run.posting_date,
                reason=reason,
                idempotency_key=f"rev-payroll-run-{run.id}",
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
            run.reversal_voucher_id = rev.id
        for l in run.liabilities:
            l.balance_due = Decimal("0.0000")
            l.status = "REVERSED"
        run.status = "REVERSED"
        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="payroll.run.reversed",
            entity_type="payroll_run",
            entity_id=str(run.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"reason": reason},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _load_run_response(db, ctx=ctx, company=company, run_id=run.id)


def _load_run_response(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    run_id: uuid.UUID,
    warnings: list[str] | None = None,
) -> PayrollRunResponse:
    run = db.scalar(
        select(PayrollRun)
        .options(joinedload(PayrollRun.lines), joinedload(PayrollRun.liabilities))
        .where(PayrollRun.id == run_id, PayrollRun.organization_id == ctx.organization.id, PayrollRun.company_id == company.id)
    )
    if run is None:
        raise AppError(code="PAYROLL_RUN_NOT_FOUND", message="Payroll run not found.", status_code=404)
    return _build_run_response(db, company.id, run, warnings=warnings or [])


def _build_run_response(
    db: Session, company_id: uuid.UUID, run: PayrollRun, warnings: list[str]
) -> PayrollRunResponse:
    emps = {e.id: e for e in db.scalars(select(Employee).where(Employee.company_id == company_id)).all()}
    depts = {d.id: d.name for d in db.scalars(select(PayrollDepartment).where(PayrollDepartment.company_id == company_id)).all()}
    ledgers = {l.id: l for l in db.scalars(select(Ledger).where(Ledger.company_id == company_id)).all()}

    return PayrollRunResponse(
        id=run.id,
        company_id=run.company_id,
        financial_year_id=run.financial_year_id,
        run_number=run.run_number,
        pay_period_start=run.pay_period_start,
        pay_period_end=run.pay_period_end,
        posting_date=run.posting_date,
        status=run.status,  # type: ignore[arg-type]
        total_gross_earnings=str(_q4(run.total_gross_earnings)),
        total_employee_deductions=str(_q4(run.total_employee_deductions)),
        total_net_pay=str(_q4(run.total_net_pay)),
        total_employer_contributions=str(_q4(run.total_employer_contributions)),
        voucher_id=run.voucher_id,
        reversal_voucher_id=run.reversal_voucher_id,
        notes=run.notes,
        compliance_notice=PAYROLL_COMPLIANCE_NOTICE,
        warnings=warnings,
        lines=[
            PayrollRunLineResponse(
                id=ln.id,
                payroll_run_id=ln.payroll_run_id,
                employee_id=ln.employee_id,
                employee_code=emps[ln.employee_id].employee_code,
                employee_name=emps[ln.employee_id].full_name,
                department_name=(
                    depts.get(emps[ln.employee_id].department_id)  # type: ignore[arg-type]
                    if emps[ln.employee_id].department_id is not None
                    else None
                ),
                cost_centre_id=ln.cost_centre_id,
                payslip_number=ln.payslip_number,
                calendar_days=str(ln.calendar_days),
                payable_days=str(ln.payable_days),
                lop_days=str(ln.lop_days),
                overtime_hours=str(ln.overtime_hours),
                gross_earnings=str(_q4(ln.gross_earnings)),
                pf_employee=str(_q4(ln.pf_employee)),
                pf_employer=str(_q4(ln.pf_employer)),
                esi_employee=str(_q4(ln.esi_employee)),
                esi_employer=str(_q4(ln.esi_employer)),
                pt_amount=str(_q4(ln.pt_amount)),
                tds_amount=str(_q4(ln.tds_amount)),
                other_deductions=str(_q4(ln.other_deductions)),
                total_deductions=str(_q4(ln.total_deductions)),
                net_pay=str(_q4(ln.net_pay)),
                total_employer_contributions=str(_q4(ln.total_employer_contributions)),
                components=[PayslipComponentRow(**c) for c in json.loads(ln.components_breakdown_json or "[]")],
            )
            for ln in run.lines
            if ln.employee_id in emps
        ],
        liabilities=[
            PayrollLiabilityResponse(
                id=lb.id,
                payroll_run_id=lb.payroll_run_id,
                liability_type=lb.liability_type,
                ledger_id=lb.ledger_id,
                ledger_code=ledgers[lb.ledger_id].code,
                ledger_name=ledgers[lb.ledger_id].name,
                assessed_amount=str(_q4(lb.assessed_amount)),
                paid_amount=str(_q4(lb.paid_amount)),
                balance_due=str(_q4(lb.balance_due)),
                status=lb.status,
                due_date=lb.due_date,
            )
            for lb in run.liabilities
            if lb.ledger_id in ledgers
        ],
    )


def list_payroll_runs(db: Session, *, ctx: TenantContext, company: Company) -> list[PayrollRunResponse]:
    runs = list(
        db.scalars(
            select(PayrollRun)
            .options(joinedload(PayrollRun.lines), joinedload(PayrollRun.liabilities))
            .where(PayrollRun.organization_id == ctx.organization.id, PayrollRun.company_id == company.id)
            .order_by(PayrollRun.pay_period_start.desc(), PayrollRun.run_number.desc())
        )
        .unique()
        .all()
    )
    return [_build_run_response(db, company.id, r, warnings=[]) for r in runs]


def get_payroll_reconciliation(db: Session, *, ctx: TenantContext, company: Company) -> PayrollReconciliationResponse:
    liabilities = list(
        db.scalars(select(PayrollLiability).where(PayrollLiability.company_id == company.id, PayrollLiability.status != "REVERSED")).all()
    )
    ledgers = {l.id: l for l in db.scalars(select(Ledger).where(Ledger.company_id == company.id)).all()}

    sub_by_ledger: dict[tuple[str, uuid.UUID], Decimal] = defaultdict(lambda: Decimal("0.0000"))
    ledger_ids: set[uuid.UUID] = set()
    for lb in liabilities:
        sub_by_ledger[(lb.liability_type, lb.ledger_id)] = _q4(sub_by_ledger[(lb.liability_type, lb.ledger_id)] + lb.balance_due)
        ledger_ids.add(lb.ledger_id)

    # Also summarize aggregate per ledger_id to compare cleanly without double-counting shared ledgers
    sub_total_per_ledger: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    label_per_ledger: dict[uuid.UUID, str] = {}
    for (ltype, lid), amt in sub_by_ledger.items():
        sub_total_per_ledger[lid] = _q4(sub_total_per_ledger[lid] + amt)
        label_per_ledger[lid] = f"{label_per_ledger[lid]} + {ltype}" if lid in label_per_ledger else ltype

    rows: list[PayrollReconciliationRow] = []
    tot_sub = Decimal("0.0000")
    tot_gl = Decimal("0.0000")

    for lid in sorted(ledger_ids, key=lambda x: ledgers[x].code if x in ledgers else str(x)):
        led = ledgers.get(lid)
        if led is None:
            continue
        sub_due = sub_total_per_ledger[lid]
        ob_rows = db.scalars(select(LedgerOpeningBalance).where(LedgerOpeningBalance.company_id == company.id, LedgerOpeningBalance.ledger_id == lid)).all()
        gl_bal = Decimal("0.0000")
        for ob in ob_rows:
            gl_bal += _q4(ob.amount if ob.direction == "CREDIT" else -ob.amount)
        je_dr, je_cr = db.execute(
            select(
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            ).where(JournalEntry.company_id == company.id, JournalEntry.ledger_id == lid)
        ).one()
        gl_bal = _q4(gl_bal + Decimal(str(je_cr)) - Decimal(str(je_dr)))
        diff = _q4(sub_due - gl_bal)
        tot_sub = _q4(tot_sub + sub_due)
        tot_gl = _q4(tot_gl + gl_bal)
        rows.append(
            PayrollReconciliationRow(
                liability_type=label_per_ledger.get(lid, ""),
                ledger_id=lid,
                ledger_code=led.code,
                ledger_name=led.name,
                subledger_due=str(sub_due),
                gl_credit_balance=str(gl_bal),
                gl_difference=str(diff),
            )
        )

    tot_diff = _q4(tot_sub - tot_gl)
    return PayrollReconciliationResponse(
        company_id=company.id,
        currency_code=company.base_currency,
        rows=rows,
        total_subledger_due=str(tot_sub),
        total_gl_balance=str(tot_gl),
        total_difference=str(tot_diff),
        reconciled=(tot_diff == Decimal("0.0000")),
    )
