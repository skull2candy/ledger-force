"""FastAPI endpoints for Manufacturing Settings, Production Orders, Material Issues, WIP, Scrap & Job Costing."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.modules.companies.service import get_authorized_company
from app.modules.manufacturing.schemas import (
    ManufacturingSettingsResponse,
    ManufacturingSettingsUpsertRequest,
    ProductionCompletionRequest,
    ProductionCostEntryRequest,
    ProductionMaterialIssueRequest,
    ProductionOrderCreateRequest,
    ProductionOrderResponse,
    WipJobCostingReportResponse,
)
from app.modules.manufacturing.service import (
    close_production_order,
    complete_production_order,
    create_production_order,
    get_or_init_mfg_settings,
    get_wip_job_costing_report,
    issue_materials_to_order,
    list_production_orders,
    record_production_cost,
    upsert_mfg_settings,
)

router = APIRouter(tags=["manufacturing"])


class CloseOrderBody(BaseModel):
    close_date: date
    variance_ledger_id: uuid.UUID | None = None


@router.get("/companies/{company_id}/manufacturing/settings", response_model=ManufacturingSettingsResponse)
def get_settings(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("manufacturing:read")),
) -> ManufacturingSettingsResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    s = get_or_init_mfg_settings(db, organization_id=ctx.organization.id, company=company)
    db.commit()
    return ManufacturingSettingsResponse(
        id=s.id,
        company_id=s.company_id,
        default_wip_ledger_id=s.default_wip_ledger_id,
        default_labour_absorbed_ledger_id=s.default_labour_absorbed_ledger_id,
        default_overhead_absorbed_ledger_id=s.default_overhead_absorbed_ledger_id,
        default_scrap_recovery_ledger_id=s.default_scrap_recovery_ledger_id,
        default_wastage_loss_ledger_id=s.default_wastage_loss_ledger_id,
        default_variance_ledger_id=s.default_variance_ledger_id,
        default_raw_godown_id=s.default_raw_godown_id,
        default_fg_godown_id=s.default_fg_godown_id,
        default_scrap_godown_id=s.default_scrap_godown_id,
    )


@router.put("/companies/{company_id}/manufacturing/settings", response_model=ManufacturingSettingsResponse)
def put_settings(
    company_id: uuid.UUID,
    payload: ManufacturingSettingsUpsertRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("manufacturing:write")),
) -> ManufacturingSettingsResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    s = upsert_mfg_settings(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return ManufacturingSettingsResponse(
        id=s.id,
        company_id=s.company_id,
        default_wip_ledger_id=s.default_wip_ledger_id,
        default_labour_absorbed_ledger_id=s.default_labour_absorbed_ledger_id,
        default_overhead_absorbed_ledger_id=s.default_overhead_absorbed_ledger_id,
        default_scrap_recovery_ledger_id=s.default_scrap_recovery_ledger_id,
        default_wastage_loss_ledger_id=s.default_wastage_loss_ledger_id,
        default_variance_ledger_id=s.default_variance_ledger_id,
        default_raw_godown_id=s.default_raw_godown_id,
        default_fg_godown_id=s.default_fg_godown_id,
        default_scrap_godown_id=s.default_scrap_godown_id,
    )


@router.get("/companies/{company_id}/manufacturing/production-orders", response_model=list[ProductionOrderResponse])
def get_orders(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("manufacturing:read")),
) -> list[ProductionOrderResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return list_production_orders(db, ctx=ctx, company=company)


@router.post(
    "/companies/{company_id}/manufacturing/production-orders",
    response_model=ProductionOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_order(
    company_id: uuid.UUID,
    payload: ProductionOrderCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("manufacturing:write")),
) -> ProductionOrderResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_production_order(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post(
    "/companies/{company_id}/manufacturing/production-orders/{order_id}/issue-materials",
    response_model=ProductionOrderResponse,
)
def post_issue_materials(
    company_id: uuid.UUID,
    order_id: uuid.UUID,
    payload: ProductionMaterialIssueRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("manufacturing:post")),
) -> ProductionOrderResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return issue_materials_to_order(
        db,
        ctx=ctx,
        company=company,
        order_id=order_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post(
    "/companies/{company_id}/manufacturing/production-orders/{order_id}/record-cost",
    response_model=ProductionOrderResponse,
)
def post_cost_entry(
    company_id: uuid.UUID,
    order_id: uuid.UUID,
    payload: ProductionCostEntryRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("manufacturing:post")),
) -> ProductionOrderResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return record_production_cost(
        db,
        ctx=ctx,
        company=company,
        order_id=order_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post(
    "/companies/{company_id}/manufacturing/production-orders/{order_id}/complete",
    response_model=ProductionOrderResponse,
)
def post_complete_order(
    company_id: uuid.UUID,
    order_id: uuid.UUID,
    payload: ProductionCompletionRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("manufacturing:post")),
) -> ProductionOrderResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return complete_production_order(
        db,
        ctx=ctx,
        company=company,
        order_id=order_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post(
    "/companies/{company_id}/manufacturing/production-orders/{order_id}/close",
    response_model=ProductionOrderResponse,
)
def post_close_order(
    company_id: uuid.UUID,
    order_id: uuid.UUID,
    payload: CloseOrderBody,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("manufacturing:post")),
) -> ProductionOrderResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return close_production_order(
        db,
        ctx=ctx,
        company=company,
        order_id=order_id,
        close_date=payload.close_date,
        variance_ledger_id=payload.variance_ledger_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/manufacturing/reports/wip-job-costing", response_model=WipJobCostingReportResponse)
def report_wip_job_costing(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("manufacturing:read")),
) -> WipJobCostingReportResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_wip_job_costing_report(db, ctx=ctx, company=company)
