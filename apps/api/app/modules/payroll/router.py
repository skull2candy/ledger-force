"""FastAPI endpoints for Payroll, Employees, Attendance, Leave, Statutory Rules, Payslips & GL Posting."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.modules.companies.service import get_authorized_company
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
    LeaveTypeResponse,
    PayComponentCreateRequest,
    PayComponentResponse,
    PayrollDepartmentCreateRequest,
    PayrollDepartmentResponse,
    PayrollLiabilityPayRequest,
    PayrollReconciliationResponse,
    PayrollRunCreateRequest,
    PayrollRunResponse,
    PayrollSettingsResponse,
    PayrollSettingsUpsertRequest,
    PayrollStatutoryRuleCreateRequest,
    PayrollStatutoryRuleResponse,
    SalaryStructureCreateRequest,
    SalaryStructureResponse,
)
from app.modules.payroll.service import (
    approve_payroll_run,
    assign_employee_salary,
    create_and_calculate_payroll_run,
    create_department,
    create_employee,
    create_leave_request,
    create_leave_type,
    create_pay_component,
    create_salary_structure,
    create_statutory_rule,
    decide_leave_request,
    get_or_init_payroll_settings,
    get_payroll_reconciliation,
    list_attendance,
    list_departments,
    list_employee_salary_assignments,
    list_employees,
    list_leave_requests,
    list_leave_types,
    list_pay_components,
    list_payroll_runs,
    list_salary_structures,
    list_statutory_rules,
    pay_payroll_liability,
    post_payroll_run,
    record_attendance_batch,
    reverse_payroll_run,
    to_settings_response,
    upsert_payroll_settings,
)

router = APIRouter(tags=["payroll"])


class LeaveDecisionBody(BaseModel):
    approve: bool


class ReversePayrollBody(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.get("/companies/{company_id}/payroll/settings", response_model=PayrollSettingsResponse)
def get_settings(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> PayrollSettingsResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    s = get_or_init_payroll_settings(db, organization_id=ctx.organization.id, company=company)
    db.commit()
    return to_settings_response(s)


@router.put("/companies/{company_id}/payroll/settings", response_model=PayrollSettingsResponse)
def put_settings(
    company_id: uuid.UUID,
    payload: PayrollSettingsUpsertRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> PayrollSettingsResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return upsert_payroll_settings(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/payroll/departments", response_model=list[PayrollDepartmentResponse])
def get_depts(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[PayrollDepartmentResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_departments(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/payroll/departments",
    response_model=PayrollDepartmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_dept(
    company_id: uuid.UUID,
    payload: PayrollDepartmentCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> PayrollDepartmentResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_department(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/payroll/employees", response_model=list[EmployeeResponse])
def get_emps(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[EmployeeResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_employees(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/payroll/employees",
    response_model=EmployeeResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_emp(
    company_id: uuid.UUID,
    payload: EmployeeCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> EmployeeResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_employee(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/payroll/components", response_model=list[PayComponentResponse])
def get_components(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[PayComponentResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_pay_components(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/payroll/components",
    response_model=PayComponentResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_component(
    company_id: uuid.UUID,
    payload: PayComponentCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> PayComponentResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_pay_component(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/payroll/statutory-rules", response_model=list[PayrollStatutoryRuleResponse])
def get_stat_rules(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[PayrollStatutoryRuleResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_statutory_rules(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/payroll/statutory-rules",
    response_model=PayrollStatutoryRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_stat_rule(
    company_id: uuid.UUID,
    payload: PayrollStatutoryRuleCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> PayrollStatutoryRuleResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_statutory_rule(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/payroll/salary-structures", response_model=list[SalaryStructureResponse])
def get_structures(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[SalaryStructureResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_salary_structures(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/payroll/salary-structures",
    response_model=SalaryStructureResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_structure(
    company_id: uuid.UUID,
    payload: SalaryStructureCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> SalaryStructureResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_salary_structure(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/payroll/salary-assignments", response_model=list[EmployeeSalaryAssignmentResponse])
def get_assignments(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[EmployeeSalaryAssignmentResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_employee_salary_assignments(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/payroll/salary-assignments",
    response_model=EmployeeSalaryAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_assignment(
    company_id: uuid.UUID,
    payload: EmployeeSalaryAssignRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> EmployeeSalaryAssignmentResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return assign_employee_salary(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/payroll/leave-types", response_model=list[LeaveTypeResponse])
def get_leave_types(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[LeaveTypeResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return [
        LeaveTypeResponse(
            id=lt.id,
            company_id=lt.company_id,
            code=lt.code,
            name=lt.name,
            is_paid=lt.is_paid,
            annual_quota_days=str(lt.annual_quota_days),
            is_active=lt.is_active,
        )
        for lt in list_leave_types(db, ctx=ctx, company=company)
    ]


@router.post(
    "/companies/{company_id}/payroll/leave-types",
    response_model=LeaveTypeResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_leave_type(
    company_id: uuid.UUID,
    payload: LeaveTypeCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> LeaveTypeResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    lt = create_leave_type(db, ctx=ctx, company=company, payload=payload)
    return LeaveTypeResponse(
        id=lt.id,
        company_id=lt.company_id,
        code=lt.code,
        name=lt.name,
        is_paid=lt.is_paid,
        annual_quota_days=str(lt.annual_quota_days),
        is_active=lt.is_active,
    )


@router.get("/companies/{company_id}/payroll/leave-requests", response_model=list[LeaveRequestResponse])
def get_leave_reqs(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[LeaveRequestResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_leave_requests(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/payroll/leave-requests",
    response_model=LeaveRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_leave_req(
    company_id: uuid.UUID,
    payload: LeaveRequestCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> LeaveRequestResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_leave_request(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/companies/{company_id}/payroll/leave-requests/{leave_id}/decide", response_model=LeaveRequestResponse)
def post_leave_decide(
    company_id: uuid.UUID,
    leave_id: uuid.UUID,
    payload: LeaveDecisionBody,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:approve")),
) -> LeaveRequestResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return decide_leave_request(
        db,
        ctx=ctx,
        company=company,
        request_id_param=leave_id,
        approve=payload.approve,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/payroll/attendance", response_model=list[AttendanceEntryResponse])
def get_attendance(
    company_id: uuid.UUID,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[AttendanceEntryResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_attendance(db, ctx=ctx, company=company, from_date=from_date, to_date=to_date)


@router.post("/companies/{company_id}/payroll/attendance", response_model=list[AttendanceEntryResponse])
def post_attendance(
    company_id: uuid.UUID,
    payload: AttendanceBatchRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> list[AttendanceEntryResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return record_attendance_batch(db, ctx=ctx, company=company, payload=payload)


@router.get("/companies/{company_id}/payroll/runs", response_model=list[PayrollRunResponse])
def get_runs(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> list[PayrollRunResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_payroll_runs(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/payroll/runs",
    response_model=PayrollRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_create_run(
    company_id: uuid.UUID,
    payload: PayrollRunCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:write")),
) -> PayrollRunResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_and_calculate_payroll_run(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/companies/{company_id}/payroll/runs/{run_id}/approve", response_model=PayrollRunResponse)
def post_approve_run(
    company_id: uuid.UUID,
    run_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:approve")),
) -> PayrollRunResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return approve_payroll_run(
        db,
        ctx=ctx,
        company=company,
        run_id=run_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/companies/{company_id}/payroll/runs/{run_id}/post", response_model=PayrollRunResponse)
def post_gl_run(
    company_id: uuid.UUID,
    run_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:post")),
) -> PayrollRunResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return post_payroll_run(
        db,
        ctx=ctx,
        company=company,
        run_id=run_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/companies/{company_id}/payroll/runs/{run_id}/reverse", response_model=PayrollRunResponse)
def post_reverse_run(
    company_id: uuid.UUID,
    run_id: uuid.UUID,
    payload: ReversePayrollBody,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:post")),
) -> PayrollRunResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return reverse_payroll_run(
        db,
        ctx=ctx,
        company=company,
        run_id=run_id,
        reason=payload.reason,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/companies/{company_id}/payroll/liabilities/{liability_id}/pay", response_model=PayrollRunResponse)
def post_pay_liability(
    company_id: uuid.UUID,
    liability_id: uuid.UUID,
    payload: PayrollLiabilityPayRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:pay")),
) -> PayrollRunResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return pay_payroll_liability(
        db,
        ctx=ctx,
        company=company,
        liability_id=liability_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/payroll/reports/reconciliation", response_model=PayrollReconciliationResponse)
def report_payroll_reconciliation(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("payroll:read")),
) -> PayrollReconciliationResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_payroll_reconciliation(db, ctx=ctx, company=company)
