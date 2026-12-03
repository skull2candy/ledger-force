"""FastAPI endpoints for Cost Accounting, Overhead Allocations, Budgets & Profitability Analytics."""

from datetime import date
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.modules.companies.service import get_authorized_company
from app.modules.costing.schemas import (
    BudgetVarianceResponse,
    CostAllocationBatchResponse,
    CostAllocationExecuteRequest,
    CostAllocationRuleCreateRequest,
    CostAllocationRuleResponse,
    CostAnalysisResponse,
    CostBudgetCreateRequest,
    CostBudgetResponse,
    CostCentreProfileResponse,
    CostCentreProfileUpsertRequest,
    ProjectProfitabilityResponse,
)
from app.modules.costing.service import (
    approve_cost_budget,
    create_allocation_rule,
    create_cost_budget,
    execute_cost_allocation,
    get_budget_variance_report,
    get_cost_analysis_report,
    get_project_profitability_report,
    list_allocation_batches,
    list_allocation_rules,
    list_cost_budgets,
    list_cost_centre_profiles,
    reverse_allocation_batch,
    upsert_cost_centre_profile,
)

router = APIRouter(tags=["cost-accounting"])


class ReverseAllocationBody(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.get("/companies/{company_id}/costing/profiles", response_model=list[CostCentreProfileResponse])
def list_profiles(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:read")),
) -> list[CostCentreProfileResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_cost_centre_profiles(db, ctx=ctx, company=company)


@router.put("/companies/{company_id}/costing/profiles", response_model=CostCentreProfileResponse)
def upsert_profile(
    company_id: uuid.UUID,
    payload: CostCentreProfileUpsertRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:write")),
) -> CostCentreProfileResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return upsert_cost_centre_profile(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/costing/allocation-rules", response_model=list[CostAllocationRuleResponse])
def get_alloc_rules(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:read")),
) -> list[CostAllocationRuleResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_allocation_rules(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/costing/allocation-rules",
    response_model=CostAllocationRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_alloc_rule(
    company_id: uuid.UUID,
    payload: CostAllocationRuleCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:write")),
) -> CostAllocationRuleResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_allocation_rule(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/costing/allocations", response_model=list[CostAllocationBatchResponse])
def get_alloc_batches(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:read")),
) -> list[CostAllocationBatchResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_allocation_batches(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/costing/allocations",
    response_model=CostAllocationBatchResponse,
    status_code=status.HTTP_201_CREATED,
)
def run_alloc_batch(
    company_id: uuid.UUID,
    payload: CostAllocationExecuteRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:approve")),
) -> CostAllocationBatchResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return execute_cost_allocation(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post(
    "/companies/{company_id}/costing/allocations/{batch_id}/reverse",
    response_model=CostAllocationBatchResponse,
)
def reverse_alloc_batch(
    company_id: uuid.UUID,
    batch_id: uuid.UUID,
    payload: ReverseAllocationBody,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:approve")),
) -> CostAllocationBatchResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return reverse_allocation_batch(
        db,
        ctx=ctx,
        company=company,
        batch_id=batch_id,
        reason=payload.reason,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/costing/budgets", response_model=list[CostBudgetResponse])
def get_budgets(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:read")),
) -> list[CostBudgetResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_cost_budgets(db, ctx=ctx, company=company, financial_year_id=financial_year_id)


@router.post(
    "/companies/{company_id}/costing/budgets",
    response_model=CostBudgetResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_budget(
    company_id: uuid.UUID,
    payload: CostBudgetCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:write")),
) -> CostBudgetResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_cost_budget(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/companies/{company_id}/costing/budgets/{budget_id}/approve", response_model=CostBudgetResponse)
def approve_budget(
    company_id: uuid.UUID,
    budget_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:approve")),
) -> CostBudgetResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return approve_cost_budget(
        db,
        ctx=ctx,
        company=company,
        budget_id=budget_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/costing/reports/project-profitability", response_model=ProjectProfitabilityResponse)
def report_project_profitability(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    centre_type: str | None = None,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:read")),
) -> ProjectProfitabilityResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_project_profitability_report(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
        centre_type=centre_type,
    )


@router.get("/companies/{company_id}/costing/reports/budget-variance", response_model=BudgetVarianceResponse)
def report_budget_variance(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = None,
    cost_centre_id: uuid.UUID | None = None,
    include_draft: bool = Query(default=False),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:read")),
) -> BudgetVarianceResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_budget_variance_report(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        cost_centre_id=cost_centre_id,
        include_draft=include_draft,
    )


@router.get("/companies/{company_id}/costing/reports/cost-analysis", response_model=CostAnalysisResponse)
def report_cost_analysis(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("costing:read")),
) -> CostAnalysisResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_cost_analysis_report(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
    )
