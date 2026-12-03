"""Business logic for Manufacturing Production Orders, Material Issues, Labour/Overhead Absorption, WIP, Scrap, Wastage & Job Costing."""

import uuid
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.exceptions import AppError
from app.modules.companies.models import Company, FinancialYear
from app.modules.inventory.models import BillOfMaterial, Godown, StockItem, UnitOfMeasure
from app.modules.inventory.service import (
    _apply_inbound_movement,
    _apply_outbound_movement,
    _get_item_asset_ledger_id,
    _resolve_conversion_factor,
    _resolve_or_create_batch,
    get_or_init_inventory_settings,
)
from app.modules.ledger.models import JournalEntry
from app.modules.ledger.schemas import VoucherCreateRequest, VoucherLineInput
from app.modules.ledger.service import create_draft_voucher, post_voucher
from app.modules.manufacturing.models import (
    ManufacturingSettings,
    ProductionCompletion,
    ProductionCostEntry,
    ProductionMaterialIssue,
    ProductionMaterialIssueLine,
    ProductionOrder,
    ProductionOrderComponent,
)
from app.modules.manufacturing.schemas import (
    ManufacturingSettingsUpsertRequest,
    ProductionCompletionRequest,
    ProductionCompletionResponse,
    ProductionCostEntryRequest,
    ProductionCostEntryResponse,
    ProductionMaterialIssueLineResponse,
    ProductionMaterialIssueRequest,
    ProductionMaterialIssueResponse,
    ProductionOrderComponentResponse,
    ProductionOrderCreateRequest,
    ProductionOrderResponse,
    WipJobCostingReportResponse,
    WipJobCostingRow,
)
from app.modules.masters.models import CostCentre, Ledger, LedgerOpeningBalance


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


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
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return fy


def _validate_ledger(db: Session, *, company_id: uuid.UUID, ledger_id: uuid.UUID | None, label: str) -> uuid.UUID | None:
    if ledger_id is None:
        return None
    lid = db.scalar(
        select(Ledger.id).where(Ledger.id == ledger_id, Ledger.company_id == company_id, Ledger.status == "ACTIVE")
    )
    if lid is None:
        raise AppError(code="LEDGER_NOT_FOUND", message=f"Active ledger for '{label}' not found.", status_code=404)
    return lid


def _validate_godown(db: Session, *, company_id: uuid.UUID, godown_id: uuid.UUID | None, label: str) -> uuid.UUID | None:
    if godown_id is None:
        return None
    gd = db.scalar(select(Godown.id).where(Godown.id == godown_id, Godown.company_id == company_id, Godown.is_active.is_(True)))
    if gd is None:
        raise AppError(code="GODOWN_NOT_FOUND", message=f"Active godown for '{label}' not found.", status_code=404)
    return gd


def get_or_init_mfg_settings(db: Session, *, organization_id: uuid.UUID, company: Company) -> ManufacturingSettings:
    s = db.scalar(select(ManufacturingSettings).where(ManufacturingSettings.company_id == company.id))
    if s is None:
        s = ManufacturingSettings(organization_id=organization_id, company_id=company.id)
        db.add(s)
        db.flush()
    return s


def upsert_mfg_settings(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: ManufacturingSettingsUpsertRequest,
    request_id: str | None,
    ip_address: str | None,
) -> ManufacturingSettings:
    s = get_or_init_mfg_settings(db, organization_id=ctx.organization.id, company=company)
    s.default_wip_ledger_id = _validate_ledger(db, company_id=company.id, ledger_id=payload.default_wip_ledger_id, label="WIP")
    s.default_labour_absorbed_ledger_id = _validate_ledger(
        db, company_id=company.id, ledger_id=payload.default_labour_absorbed_ledger_id, label="Labour Absorbed"
    )
    s.default_overhead_absorbed_ledger_id = _validate_ledger(
        db, company_id=company.id, ledger_id=payload.default_overhead_absorbed_ledger_id, label="Overhead Absorbed"
    )
    s.default_scrap_recovery_ledger_id = _validate_ledger(
        db, company_id=company.id, ledger_id=payload.default_scrap_recovery_ledger_id, label="Scrap Recovery"
    )
    s.default_wastage_loss_ledger_id = _validate_ledger(
        db, company_id=company.id, ledger_id=payload.default_wastage_loss_ledger_id, label="Wastage Loss"
    )
    s.default_variance_ledger_id = _validate_ledger(
        db, company_id=company.id, ledger_id=payload.default_variance_ledger_id, label="Manufacturing Variance"
    )
    s.default_raw_godown_id = _validate_godown(db, company_id=company.id, godown_id=payload.default_raw_godown_id, label="Raw Godown")
    s.default_fg_godown_id = _validate_godown(db, company_id=company.id, godown_id=payload.default_fg_godown_id, label="FG Godown")
    s.default_scrap_godown_id = _validate_godown(
        db, company_id=company.id, godown_id=payload.default_scrap_godown_id, label="Scrap Godown"
    )
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="manufacturing.settings.updated",
        entity_type="manufacturing_settings",
        entity_id=str(s.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={},
    )
    db.commit()
    db.refresh(s)
    return s


def _post_balanced_mfg_voucher(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    fy: FinancialYear,
    branch_id: uuid.UUID | None,
    cost_centre_id: uuid.UUID | None,
    posting_date: date,
    ref_number: str,
    narration: str,
    debits: dict[uuid.UUID, Decimal],
    credits: dict[uuid.UUID, Decimal],
    idempotency_key: str,
    request_id: str | None,
    ip_address: str | None,
) -> uuid.UUID | None:
    net_by_ledger: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    for lid, amt in debits.items():
        net_by_ledger[lid] += _q4(amt)
    for lid, amt in credits.items():
        net_by_ledger[lid] -= _q4(amt)

    lines = [
        VoucherLineInput(
            ledger_id=lid,
            cost_centre_id=cost_centre_id,
            debit_amount=amt if amt > 0 else Decimal("0.0000"),
            credit_amount=-amt if amt < 0 else Decimal("0.0000"),
        )
        for lid, amt in net_by_ledger.items()
        if amt != Decimal("0.0000")
    ]
    if len(lines) < 2:
        return None

    draft = create_draft_voucher(
        db,
        ctx=ctx,
        company=company,
        payload=VoucherCreateRequest(
            financial_year_id=fy.id,
            branch_id=branch_id,
            voucher_type="JOURNAL",
            voucher_date=posting_date,
            posting_date=posting_date,
            currency_code=company.base_currency,
            exchange_rate=Decimal("1.000000"),
            reference_number=ref_number,
            reference_date=posting_date,
            narration=narration,
            lines=lines,
        ),
        request_id=request_id,
        ip_address=ip_address,
        auto_commit=False,
    )
    posted = post_voucher(
        db,
        ctx=ctx,
        company=company,
        voucher_id=draft.id,
        idempotency_key=idempotency_key,
        request_id=request_id,
        ip_address=ip_address,
        auto_commit=False,
    )
    return posted.id


def _load_order(db: Session, *, organization_id: uuid.UUID, company_id: uuid.UUID, order_id: uuid.UUID) -> ProductionOrder:
    order = db.scalar(
        select(ProductionOrder)
        .options(
            joinedload(ProductionOrder.components),
            joinedload(ProductionOrder.material_issues).joinedload(ProductionMaterialIssue.lines),
            joinedload(ProductionOrder.cost_entries),
            joinedload(ProductionOrder.completions),
        )
        .where(
            ProductionOrder.id == order_id,
            ProductionOrder.organization_id == organization_id,
            ProductionOrder.company_id == company_id,
        )
    )
    if order is None:
        raise AppError(code="PRODUCTION_ORDER_NOT_FOUND", message="Production order not found.", status_code=404)
    return order


def _to_order_response(db: Session, company_id: uuid.UUID, order: ProductionOrder) -> ProductionOrderResponse:
    items = {i.id: i for i in db.scalars(select(StockItem).where(StockItem.company_id == company_id)).all()}
    units = {u.id: u for u in db.scalars(select(UnitOfMeasure).where(UnitOfMeasure.company_id == company_id)).all()}
    fg_item = items[order.finished_item_id]
    out_unit = units[order.output_unit_id]

    return ProductionOrderResponse(
        id=order.id,
        company_id=order.company_id,
        financial_year_id=order.financial_year_id,
        branch_id=order.branch_id,
        cost_centre_id=order.cost_centre_id,
        order_number=order.order_number,
        order_date=order.order_date,
        target_completion_date=order.target_completion_date,
        bom_id=order.bom_id,
        finished_item_id=order.finished_item_id,
        finished_item_sku=fg_item.sku,
        finished_item_name=fg_item.name,
        output_unit_id=order.output_unit_id,
        output_unit_code=out_unit.symbol,
        source_godown_id=order.source_godown_id,
        finished_godown_id=order.finished_godown_id,
        scrap_godown_id=order.scrap_godown_id,
        wip_ledger_id=order.wip_ledger_id,
        planned_quantity=str(_q4(order.planned_quantity)),
        produced_quantity=str(_q4(order.produced_quantity)),
        scrap_quantity=str(_q4(order.scrap_quantity)),
        wastage_quantity=str(_q4(order.wastage_quantity)),
        status=order.status,  # type: ignore[arg-type]
        total_material_issued_cost=str(_q4(order.total_material_issued_cost)),
        total_labour_cost=str(_q4(order.total_labour_cost)),
        total_overhead_cost=str(_q4(order.total_overhead_cost)),
        total_scrap_credit=str(_q4(order.total_scrap_credit)),
        total_wastage_cost=str(_q4(order.total_wastage_cost)),
        total_finished_cost=str(_q4(order.total_finished_cost)),
        total_variance_closed=str(_q4(order.total_variance_closed)),
        unit_finished_cost=str(_q4(order.unit_finished_cost)),
        wip_balance=str(_q4(order.wip_balance)),
        close_voucher_id=order.close_voucher_id,
        notes=order.notes,
        components=[
            ProductionOrderComponentResponse(
                id=c.id,
                line_number=c.line_number,
                component_item_id=c.component_item_id,
                component_sku=items[c.component_item_id].sku,
                component_name=items[c.component_item_id].name,
                unit_id=c.unit_id,
                unit_code=units[c.unit_id].symbol,
                planned_qty=str(_q4(c.planned_qty)),
                scrap_allowance_percent=str(_q4(c.scrap_allowance_percent)),
                issued_qty=str(_q4(c.issued_qty)),
                issued_cost=str(_q4(c.issued_cost)),
                default_godown_id=c.default_godown_id,
            )
            for c in order.components
        ],
        material_issues=[
            ProductionMaterialIssueResponse(
                id=iss.id,
                issue_number=iss.issue_number,
                issue_date=iss.issue_date,
                total_cost=str(_q4(iss.total_cost)),
                voucher_id=iss.voucher_id,
                notes=iss.notes,
                lines=[
                    ProductionMaterialIssueLineResponse(
                        id=ln.id,
                        item_id=ln.item_id,
                        item_sku=items[ln.item_id].sku,
                        item_name=items[ln.item_id].name,
                        godown_id=ln.godown_id,
                        batch_number=ln.batch_number,
                        txn_quantity=str(_q4(ln.txn_quantity)),
                        base_quantity=str(_q4(ln.base_quantity)),
                        unit_cost=str(_q4(ln.unit_cost)),
                        total_cost=str(_q4(ln.total_cost)),
                        stock_movement_id=ln.stock_movement_id,
                    )
                    for ln in iss.lines
                ],
            )
            for iss in order.material_issues
        ],
        cost_entries=[
            ProductionCostEntryResponse(
                id=ce.id,
                cost_date=ce.cost_date,
                cost_type=ce.cost_type,  # type: ignore[arg-type]
                description=ce.description,
                hours_or_units=str(_q4(ce.hours_or_units)),
                rate_per_unit=str(_q4(ce.rate_per_unit)),
                amount=str(_q4(ce.amount)),
                offset_ledger_id=ce.offset_ledger_id,
                voucher_id=ce.voucher_id,
            )
            for ce in order.cost_entries
        ],
        completions=[
            ProductionCompletionResponse(
                id=cp.id,
                completion_number=cp.completion_number,
                completion_date=cp.completion_date,
                finished_godown_id=cp.finished_godown_id,
                batch_number=cp.batch_number,
                finished_qty=str(_q4(cp.finished_qty)),
                finished_unit_cost=str(_q4(cp.finished_unit_cost)),
                finished_total_cost=str(_q4(cp.finished_total_cost)),
                scrap_qty=str(_q4(cp.scrap_qty)),
                scrap_value=str(_q4(cp.scrap_value)),
                wastage_qty=str(_q4(cp.wastage_qty)),
                wastage_cost=str(_q4(cp.wastage_cost)),
                wastage_reason=cp.wastage_reason,
                fg_movement_id=cp.fg_movement_id,
                scrap_movement_id=cp.scrap_movement_id,
                voucher_id=cp.voucher_id,
            )
            for cp in order.completions
        ],
    )


def create_production_order(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: ProductionOrderCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> ProductionOrderResponse:
    fy = _resolve_fy(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=payload.financial_year_id,
        session_fy_id=ctx.session.active_financial_year_id,
        on_date=payload.order_date,
    )
    if fy.status != "OPEN":
        raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"FY '{fy.label}' is {fy.status}.", status_code=409)

    mfg_settings = get_or_init_mfg_settings(db, organization_id=ctx.organization.id, company=company)
    inv_settings = get_or_init_inventory_settings(db, organization_id=ctx.organization.id, company=company)

    wip_lid = (
        payload.wip_ledger_id
        or mfg_settings.default_wip_ledger_id
        or inv_settings.default_manufacturing_wip_ledger_id
    )
    if wip_lid is None:
        raise AppError(
            code="WIP_LEDGER_REQUIRED",
            message="Configure a WIP Ledger in Manufacturing Settings or specify wip_ledger_id.",
            status_code=422,
        )
    _validate_ledger(db, company_id=company.id, ledger_id=wip_lid, label="WIP")

    if payload.cost_centre_id is not None:
        cc = db.scalar(select(CostCentre.id).where(CostCentre.id == payload.cost_centre_id, CostCentre.company_id == company.id))
        if cc is None:
            raise AppError(code="COST_CENTRE_NOT_FOUND", message="Cost centre not found.", status_code=404)

    bom: BillOfMaterial | None = None
    if payload.bom_id is not None:
        bom = db.scalar(
            select(BillOfMaterial)
            .options(joinedload(BillOfMaterial.components))
            .where(BillOfMaterial.id == payload.bom_id, BillOfMaterial.company_id == company.id)
        )
        if bom is None:
            raise AppError(code="BOM_NOT_FOUND", message="Bill of Materials not found.", status_code=404)

    fg_item_id = payload.finished_item_id or (bom.finished_item_id if bom else None)
    if fg_item_id is None:
        raise AppError(code="FINISHED_ITEM_REQUIRED", message="Specify bom_id or finished_item_id.", status_code=422)
    fg_item = db.scalar(select(StockItem).where(StockItem.id == fg_item_id, StockItem.company_id == company.id))
    if fg_item is None:
        raise AppError(code="STOCK_ITEM_NOT_FOUND", message="Finished stock item not found.", status_code=404)

    out_unit_id = payload.output_unit_id or (bom.output_unit_id if bom else fg_item.base_unit_id)

    cnt = db.scalar(
        select(func.count(ProductionOrder.id)).where(
            ProductionOrder.company_id == company.id, ProductionOrder.financial_year_id == fy.id
        )
    )
    order_number = f"WO-{fy.start_date.strftime('%y')}-{fy.end_date.strftime('%y')}-{int(cnt or 0) + 1:05d}"

    order = ProductionOrder(
        organization_id=ctx.organization.id,
        company_id=company.id,
        financial_year_id=fy.id,
        branch_id=payload.branch_id,
        cost_centre_id=payload.cost_centre_id,
        order_number=order_number,
        order_date=payload.order_date,
        target_completion_date=payload.target_completion_date,
        bom_id=bom.id if bom else None,
        finished_item_id=fg_item.id,
        output_unit_id=out_unit_id,
        source_godown_id=payload.source_godown_id or mfg_settings.default_raw_godown_id,
        finished_godown_id=payload.finished_godown_id or mfg_settings.default_fg_godown_id or (bom.default_godown_id if bom else None),
        scrap_godown_id=payload.scrap_godown_id or mfg_settings.default_scrap_godown_id,
        wip_ledger_id=wip_lid,
        planned_quantity=_q4(payload.planned_quantity),
        status="RELEASED",
        notes=payload.notes,
        created_by_user_id=ctx.user.id,
    )
    db.add(order)
    db.flush()

    if payload.components:
        for idx, comp in enumerate(payload.components, start=1):
            db.add(
                ProductionOrderComponent(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    production_order_id=order.id,
                    line_number=idx,
                    component_item_id=comp.component_item_id,
                    unit_id=comp.unit_id,
                    planned_qty=_q4(comp.planned_qty),
                    scrap_allowance_percent=_q4(comp.scrap_allowance_percent),
                    default_godown_id=comp.default_godown_id or order.source_godown_id,
                )
            )
    elif bom is not None:
        batch_scale = _q4(payload.planned_quantity / bom.output_quantity)
        for idx, bc in enumerate(bom.components, start=1):
            scaled_qty = _q4(bc.quantity_per_batch * batch_scale * (Decimal("1") + bc.scrap_percent / Decimal("100")))
            db.add(
                ProductionOrderComponent(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    production_order_id=order.id,
                    line_number=idx,
                    component_item_id=bc.component_item_id,
                    unit_id=bc.unit_id,
                    planned_qty=scaled_qty,
                    scrap_allowance_percent=_q4(bc.scrap_percent),
                    default_godown_id=bc.default_godown_id or order.source_godown_id,
                )
            )

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="manufacturing.order.created",
        entity_type="production_order",
        entity_id=str(order.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"order_number": order_number, "planned_qty": str(order.planned_quantity)},
    )
    db.commit()
    loaded = _load_order(db, organization_id=ctx.organization.id, company_id=company.id, order_id=order.id)
    return _to_order_response(db, company.id, loaded)


def list_production_orders(db: Session, *, ctx: TenantContext, company: Company) -> list[ProductionOrderResponse]:
    orders = list(
        db.scalars(
            select(ProductionOrder)
            .options(
                joinedload(ProductionOrder.components),
                joinedload(ProductionOrder.material_issues).joinedload(ProductionMaterialIssue.lines),
                joinedload(ProductionOrder.cost_entries),
                joinedload(ProductionOrder.completions),
            )
            .where(ProductionOrder.organization_id == ctx.organization.id, ProductionOrder.company_id == company.id)
            .order_by(ProductionOrder.order_date.desc(), ProductionOrder.order_number.desc())
        )
        .unique()
        .all()
    )
    return [_to_order_response(db, company.id, o) for o in orders]


def issue_materials_to_order(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    order_id: uuid.UUID,
    payload: ProductionMaterialIssueRequest,
    request_id: str | None,
    ip_address: str | None,
) -> ProductionOrderResponse:
    """Issue raw materials from warehouse godown to Manufacturing WIP + post atomic GL Voucher."""
    try:
        order = _load_order(db, organization_id=ctx.organization.id, company_id=company.id, order_id=order_id)
        if order.status not in ("RELEASED", "IN_PROGRESS"):
            raise AppError(
                code="INVALID_ORDER_STATE",
                message=f"Cannot issue materials while order is {order.status}.",
                status_code=409,
            )
        fy = _resolve_fy(
            db,
            organization_id=ctx.organization.id,
            company=company,
            financial_year_id=order.financial_year_id,
            session_fy_id=ctx.session.active_financial_year_id,
            on_date=payload.issue_date,
        )
        if fy.status != "OPEN":
            raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"FY '{fy.label}' is {fy.status}.", status_code=409)

        inv_settings = get_or_init_inventory_settings(db, organization_id=ctx.organization.id, company=company)
        issue_cnt = db.scalar(select(func.count(ProductionMaterialIssue.id)).where(ProductionMaterialIssue.company_id == company.id))
        issue_number = f"MATI-{fy.start_date.strftime('%y')}-{fy.end_date.strftime('%y')}-{int(issue_cnt or 0) + 1:05d}"

        issue = ProductionMaterialIssue(
            organization_id=ctx.organization.id,
            company_id=company.id,
            production_order_id=order.id,
            issue_number=issue_number,
            issue_date=payload.issue_date,
            total_cost=Decimal("0.0000"),
            notes=payload.notes,
            issued_by_user_id=ctx.user.id,
        )
        db.add(issue)
        db.flush()

        comp_by_item = {c.component_item_id: c for c in order.components}
        gl_debits: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
        gl_credits: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
        tot_issue_cost = Decimal("0.0000")

        for ln in payload.lines:
            item = db.scalar(select(StockItem).where(StockItem.id == ln.item_id, StockItem.company_id == company.id))
            if item is None:
                raise AppError(code="STOCK_ITEM_NOT_FOUND", message="Raw material SKU not found.", status_code=404)
            gd_id = ln.godown_id or (comp_by_item[item.id].default_godown_id if item.id in comp_by_item else None) or order.source_godown_id
            if gd_id is None:
                raise AppError(code="GODOWN_REQUIRED", message=f"Specify source godown for item '{item.sku}'.", status_code=422)
            _validate_godown(db, company_id=company.id, godown_id=gd_id, label=item.sku)

            txn_unit_id = ln.txn_unit_id or item.base_unit_id
            factor = _resolve_conversion_factor(db, company_id=company.id, item=item, from_unit_id=txn_unit_id)
            base_qty = _q4(ln.txn_quantity * factor)
            batch = _resolve_or_create_batch(
                db,
                organization_id=ctx.organization.id,
                company_id=company.id,
                item=item,
                batch_number=ln.batch_number,
                mfg_date=None,
                expiry_date=None,
                is_inbound=False,
            )

            issue_line = ProductionMaterialIssueLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                issue_id=issue.id,
                item_id=item.id,
                godown_id=gd_id,
                batch_number=ln.batch_number,
                txn_unit_id=txn_unit_id,
                txn_quantity=_q4(ln.txn_quantity),
                base_quantity=base_qty,
            )
            db.add(issue_line)
            db.flush()

            mov = _apply_outbound_movement(
                db,
                organization_id=ctx.organization.id,
                company_id=company.id,
                financial_year_id=fy.id,
                settings=inv_settings,
                source_type="PRODUCTION_ORDER",
                source_id=order.id,
                source_number=order.order_number,
                source_line_id=issue_line.id,
                movement_date=payload.issue_date,
                movement_type="MANUFACTURING_ISSUE",
                item=item,
                godown_id=gd_id,
                batch=batch,
                serial_numbers=[],
                txn_quantity=_q4(ln.txn_quantity),
                txn_unit_id=txn_unit_id,
                conversion_factor=factor,
                base_quantity=base_qty,
                serial_target_status="CONSUMED",
            )
            issue_line.unit_cost = mov.unit_cost
            issue_line.total_cost = mov.total_cost
            issue_line.stock_movement_id = mov.id
            tot_issue_cost = _q4(tot_issue_cost + mov.total_cost)

            if item.id in comp_by_item:
                comp_by_item[item.id].issued_qty = _q4(comp_by_item[item.id].issued_qty + base_qty)
                comp_by_item[item.id].issued_cost = _q4(comp_by_item[item.id].issued_cost + mov.total_cost)

            if mov.total_cost > 0:
                raw_asset_lid = _get_item_asset_ledger_id(item, inv_settings)
                gl_debits[order.wip_ledger_id] += mov.total_cost
                gl_credits[raw_asset_lid] += mov.total_cost

        issue.total_cost = tot_issue_cost
        voucher_id = _post_balanced_mfg_voucher(
            db,
            ctx=ctx,
            company=company,
            fy=fy,
            branch_id=order.branch_id,
            cost_centre_id=order.cost_centre_id,
            posting_date=payload.issue_date,
            ref_number=issue_number,
            narration=f"Material Issue {issue_number} to WIP ({order.order_number})",
            debits=gl_debits,
            credits=gl_credits,
            idempotency_key=f"mfg-issue-{issue.id}",
            request_id=request_id,
            ip_address=ip_address,
        )
        issue.voucher_id = voucher_id

        order.total_material_issued_cost = _q4(order.total_material_issued_cost + tot_issue_cost)
        order.wip_balance = _q4(order.wip_balance + tot_issue_cost)
        if order.status == "RELEASED":
            order.status = "IN_PROGRESS"

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="manufacturing.material_issued",
            entity_type="production_order",
            entity_id=str(order.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"issue_number": issue_number, "total_cost": str(tot_issue_cost)},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _to_order_response(db, company.id, _load_order(db, organization_id=ctx.organization.id, company_id=company.id, order_id=order_id))


def record_production_cost(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    order_id: uuid.UUID,
    payload: ProductionCostEntryRequest,
    request_id: str | None,
    ip_address: str | None,
) -> ProductionOrderResponse:
    """Record direct labour, machine hours, or manufacturing overhead absorbed into WIP."""
    try:
        order = _load_order(db, organization_id=ctx.organization.id, company_id=company.id, order_id=order_id)
        if order.status not in ("RELEASED", "IN_PROGRESS"):
            raise AppError(code="INVALID_ORDER_STATE", message=f"Cannot record costs while order is {order.status}.", status_code=409)
        fy = _resolve_fy(
            db,
            organization_id=ctx.organization.id,
            company=company,
            financial_year_id=order.financial_year_id,
            session_fy_id=ctx.session.active_financial_year_id,
            on_date=payload.cost_date,
        )
        if fy.status != "OPEN":
            raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"FY '{fy.label}' is {fy.status}.", status_code=409)

        mfg_settings = get_or_init_mfg_settings(db, organization_id=ctx.organization.id, company=company)
        amt = payload.amount if payload.amount is not None else _q4(payload.hours_or_units * payload.rate_per_unit)
        if amt <= 0:
            raise AppError(code="POSITIVE_COST_REQUIRED", message="Specify positive amount or hours * rate.", status_code=422)

        default_offset = (
            mfg_settings.default_labour_absorbed_ledger_id
            if payload.cost_type == "DIRECT_LABOUR"
            else mfg_settings.default_overhead_absorbed_ledger_id
        )
        offset_lid = payload.offset_ledger_id or default_offset
        if offset_lid is None:
            raise AppError(
                code="OFFSET_LEDGER_REQUIRED",
                message="Configure default Labour/Overhead Absorbed ledger or specify offset_ledger_id.",
                status_code=422,
            )
        _validate_ledger(db, company_id=company.id, ledger_id=offset_lid, label=payload.cost_type)

        ce = ProductionCostEntry(
            organization_id=ctx.organization.id,
            company_id=company.id,
            production_order_id=order.id,
            cost_date=payload.cost_date,
            cost_type=payload.cost_type,
            description=payload.description.strip(),
            hours_or_units=_q4(payload.hours_or_units),
            rate_per_unit=_q4(payload.rate_per_unit),
            amount=_q4(amt),
            offset_ledger_id=offset_lid,
            created_by_user_id=ctx.user.id,
        )
        db.add(ce)
        db.flush()

        voucher_id = _post_balanced_mfg_voucher(
            db,
            ctx=ctx,
            company=company,
            fy=fy,
            branch_id=order.branch_id,
            cost_centre_id=order.cost_centre_id,
            posting_date=payload.cost_date,
            ref_number=order.order_number,
            narration=f"WIP {payload.cost_type}: {payload.description} ({order.order_number})",
            debits={order.wip_ledger_id: _q4(amt)},
            credits={offset_lid: _q4(amt)},
            idempotency_key=f"mfg-cost-{ce.id}",
            request_id=request_id,
            ip_address=ip_address,
        )
        ce.voucher_id = voucher_id

        if payload.cost_type == "DIRECT_LABOUR":
            order.total_labour_cost = _q4(order.total_labour_cost + amt)
        else:
            order.total_overhead_cost = _q4(order.total_overhead_cost + amt)
        order.wip_balance = _q4(order.wip_balance + amt)
        if order.status == "RELEASED":
            order.status = "IN_PROGRESS"

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="manufacturing.cost_absorbed",
            entity_type="production_order",
            entity_id=str(order.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"cost_type": payload.cost_type, "amount": str(_q4(amt))},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _to_order_response(db, company.id, _load_order(db, organization_id=ctx.organization.id, company_id=company.id, order_id=order_id))


def complete_production_order(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    order_id: uuid.UUID,
    payload: ProductionCompletionRequest,
    request_id: str | None,
    ip_address: str | None,
) -> ProductionOrderResponse:
    """Receive finished goods + recoverable scrap into Inventory & record wastage from WIP."""
    try:
        order = _load_order(db, organization_id=ctx.organization.id, company_id=company.id, order_id=order_id)
        if order.status not in ("RELEASED", "IN_PROGRESS"):
            raise AppError(code="INVALID_ORDER_STATE", message=f"Cannot complete order while {order.status}.", status_code=409)
        fy = _resolve_fy(
            db,
            organization_id=ctx.organization.id,
            company=company,
            financial_year_id=order.financial_year_id,
            session_fy_id=ctx.session.active_financial_year_id,
            on_date=payload.completion_date,
        )
        if fy.status != "OPEN":
            raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"FY '{fy.label}' is {fy.status}.", status_code=409)

        mfg_settings = get_or_init_mfg_settings(db, organization_id=ctx.organization.id, company=company)
        inv_settings = get_or_init_inventory_settings(db, organization_id=ctx.organization.id, company=company)

        fg_gd_id = payload.finished_godown_id or order.finished_godown_id or mfg_settings.default_fg_godown_id
        if fg_gd_id is None:
            raise AppError(code="FG_GODOWN_REQUIRED", message="Specify finished goods destination godown.", status_code=422)
        _validate_godown(db, company_id=company.id, godown_id=fg_gd_id, label="Finished Goods")

        scrap_val = _q4(payload.scrap_value)
        wastage_val = _q4(payload.wastage_cost)
        if payload.finished_total_cost is not None:
            fg_total_cost = _q4(payload.finished_total_cost)
        elif payload.mark_completed:
            fg_total_cost = _q4(max(Decimal("0.0000"), order.wip_balance - scrap_val - wastage_val))
        else:
            rem_qty = max(payload.finished_qty, _q4(order.planned_quantity - order.produced_quantity))
            absorbable_wip = max(Decimal("0.0000"), order.wip_balance - scrap_val - wastage_val)
            fg_total_cost = _q4(absorbable_wip * payload.finished_qty / rem_qty) if rem_qty > 0 else absorbable_wip

        fg_item = db.get(StockItem, order.finished_item_id)
        assert fg_item is not None
        out_factor = _resolve_conversion_factor(db, company_id=company.id, item=fg_item, from_unit_id=order.output_unit_id)
        fg_base_qty = _q4(payload.finished_qty * out_factor)
        fg_batch = _resolve_or_create_batch(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            item=fg_item,
            batch_number=payload.batch_number,
            mfg_date=payload.completion_date,
            expiry_date=None,
            is_inbound=True,
        )

        comp_cnt = db.scalar(select(func.count(ProductionCompletion.id)).where(ProductionCompletion.company_id == company.id))
        comp_num = f"FGR-{fy.start_date.strftime('%y')}-{fy.end_date.strftime('%y')}-{int(comp_cnt or 0) + 1:05d}"

        fg_mov = _apply_inbound_movement(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            financial_year_id=fy.id,
            settings=inv_settings,
            source_type="PRODUCTION_ORDER",
            source_id=order.id,
            source_number=order.order_number,
            source_line_id=None,
            movement_date=payload.completion_date,
            movement_type="MANUFACTURING_FG_RECEIPT",
            item=fg_item,
            godown_id=fg_gd_id,
            batch=fg_batch,
            serial_numbers=[],
            txn_quantity=_q4(payload.finished_qty),
            txn_unit_id=order.output_unit_id,
            conversion_factor=out_factor,
            base_quantity=fg_base_qty,
            total_cost=fg_total_cost,
        )

        gl_debits: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
        gl_credits: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))

        if fg_total_cost > 0:
            fg_asset_lid = _get_item_asset_ledger_id(fg_item, inv_settings)
            gl_debits[fg_asset_lid] += fg_total_cost
            gl_credits[order.wip_ledger_id] += fg_total_cost

        scrap_mov_id: uuid.UUID | None = None
        if payload.scrap_qty > 0 or scrap_val > 0:
            if payload.scrap_item_id is not None:
                s_item = db.scalar(select(StockItem).where(StockItem.id == payload.scrap_item_id, StockItem.company_id == company.id))
                if s_item is None:
                    raise AppError(code="SCRAP_ITEM_NOT_FOUND", message="Scrap stock item not found.", status_code=404)
                s_gd = payload.scrap_godown_id or order.scrap_godown_id or fg_gd_id
                _validate_godown(db, company_id=company.id, godown_id=s_gd, label="Scrap")
                if payload.scrap_qty > 0:
                    s_mov = _apply_inbound_movement(
                        db,
                        organization_id=ctx.organization.id,
                        company_id=company.id,
                        financial_year_id=fy.id,
                        settings=inv_settings,
                        source_type="PRODUCTION_ORDER",
                        source_id=order.id,
                        source_number=order.order_number,
                        source_line_id=None,
                        movement_date=payload.completion_date,
                        movement_type="MANUFACTURING_SCRAP_RECEIPT",
                        item=s_item,
                        godown_id=s_gd,
                        batch=None,
                        serial_numbers=[],
                        txn_quantity=_q4(payload.scrap_qty),
                        txn_unit_id=s_item.base_unit_id,
                        conversion_factor=Decimal("1.000000"),
                        base_quantity=_q4(payload.scrap_qty),
                        total_cost=scrap_val,
                    )
                    scrap_mov_id = s_mov.id
                if scrap_val > 0:
                    s_asset_lid = _get_item_asset_ledger_id(s_item, inv_settings)
                    gl_debits[s_asset_lid] += scrap_val
                    gl_credits[order.wip_ledger_id] += scrap_val
            elif scrap_val > 0:
                s_rec_lid = mfg_settings.default_scrap_recovery_ledger_id
                if s_rec_lid is None:
                    raise AppError(
                        code="SCRAP_LEDGER_REQUIRED",
                        message="Specify scrap_item_id or configure Scrap Recovery ledger in Manufacturing Settings.",
                        status_code=422,
                    )
                gl_debits[s_rec_lid] += scrap_val
                gl_credits[order.wip_ledger_id] += scrap_val

        if wastage_val > 0:
            w_lid = mfg_settings.default_wastage_loss_ledger_id or mfg_settings.default_variance_ledger_id
            if w_lid is None:
                raise AppError(
                    code="WASTAGE_LEDGER_REQUIRED",
                    message="Configure Wastage Loss or Variance ledger in Manufacturing Settings.",
                    status_code=422,
                )
            gl_debits[w_lid] += wastage_val
            gl_credits[order.wip_ledger_id] += wastage_val

        completion = ProductionCompletion(
            organization_id=ctx.organization.id,
            company_id=company.id,
            production_order_id=order.id,
            completion_number=comp_num,
            completion_date=payload.completion_date,
            finished_godown_id=fg_gd_id,
            batch_number=payload.batch_number,
            finished_qty=_q4(payload.finished_qty),
            finished_unit_cost=fg_mov.unit_cost,
            finished_total_cost=fg_total_cost,
            scrap_item_id=payload.scrap_item_id,
            scrap_godown_id=payload.scrap_godown_id or order.scrap_godown_id,
            scrap_qty=_q4(payload.scrap_qty),
            scrap_value=scrap_val,
            wastage_qty=_q4(payload.wastage_qty),
            wastage_cost=wastage_val,
            wastage_reason=payload.wastage_reason,
            fg_movement_id=fg_mov.id,
            scrap_movement_id=scrap_mov_id,
            notes=payload.notes,
            posted_by_user_id=ctx.user.id,
        )
        db.add(completion)
        db.flush()

        voucher_id = _post_balanced_mfg_voucher(
            db,
            ctx=ctx,
            company=company,
            fy=fy,
            branch_id=order.branch_id,
            cost_centre_id=order.cost_centre_id,
            posting_date=payload.completion_date,
            ref_number=comp_num,
            narration=f"FG Completion {comp_num} for {order.order_number}",
            debits=gl_debits,
            credits=gl_credits,
            idempotency_key=f"mfg-comp-{completion.id}",
            request_id=request_id,
            ip_address=ip_address,
        )
        completion.voucher_id = voucher_id

        order.produced_quantity = _q4(order.produced_quantity + payload.finished_qty)
        order.scrap_quantity = _q4(order.scrap_quantity + payload.scrap_qty)
        order.wastage_quantity = _q4(order.wastage_quantity + payload.wastage_qty)
        order.total_scrap_credit = _q4(order.total_scrap_credit + scrap_val)
        order.total_wastage_cost = _q4(order.total_wastage_cost + wastage_val)
        order.total_finished_cost = _q4(order.total_finished_cost + fg_total_cost)
        order.wip_balance = _q4(order.wip_balance - fg_total_cost - scrap_val - wastage_val)
        order.unit_finished_cost = (
            _q4(order.total_finished_cost / order.produced_quantity) if order.produced_quantity > 0 else Decimal("0.0000")
        )
        if payload.mark_completed or order.produced_quantity >= order.planned_quantity:
            order.status = "COMPLETED"

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="manufacturing.order.completed",
            entity_type="production_order",
            entity_id=str(order.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={
                "completion_number": comp_num,
                "finished_qty": str(_q4(payload.finished_qty)),
                "finished_cost": str(fg_total_cost),
                "wip_balance": str(order.wip_balance),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _to_order_response(db, company.id, _load_order(db, organization_id=ctx.organization.id, company_id=company.id, order_id=order_id))


def close_production_order(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    order_id: uuid.UUID,
    close_date: date,
    variance_ledger_id: uuid.UUID | None,
    request_id: str | None,
    ip_address: str | None,
) -> ProductionOrderResponse:
    """Close Production Order and settle any residual WIP variance to Manufacturing Variance ledger."""
    try:
        order = _load_order(db, organization_id=ctx.organization.id, company_id=company.id, order_id=order_id)
        if order.status in ("CLOSED", "CANCELLED"):
            raise AppError(code="ALREADY_CLOSED", message=f"Order is already {order.status}.", status_code=409)
        fy = _resolve_fy(
            db,
            organization_id=ctx.organization.id,
            company=company,
            financial_year_id=order.financial_year_id,
            session_fy_id=ctx.session.active_financial_year_id,
            on_date=close_date,
        )
        if fy.status != "OPEN":
            raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"FY '{fy.label}' is {fy.status}.", status_code=409)

        mfg_settings = get_or_init_mfg_settings(db, organization_id=ctx.organization.id, company=company)
        rem_wip = _q4(order.wip_balance)
        if rem_wip != Decimal("0.0000"):
            var_lid = variance_ledger_id or mfg_settings.default_variance_ledger_id or mfg_settings.default_wastage_loss_ledger_id
            if var_lid is None:
                raise AppError(
                    code="VARIANCE_LEDGER_REQUIRED",
                    message="Specify variance_ledger_id or configure default Variance Ledger to close residual WIP.",
                    status_code=422,
                )
            _validate_ledger(db, company_id=company.id, ledger_id=var_lid, label="Variance")
            debits = {var_lid: rem_wip} if rem_wip > 0 else {order.wip_ledger_id: -rem_wip}
            credits = {order.wip_ledger_id: rem_wip} if rem_wip > 0 else {var_lid: -rem_wip}
            v_id = _post_balanced_mfg_voucher(
                db,
                ctx=ctx,
                company=company,
                fy=fy,
                branch_id=order.branch_id,
                cost_centre_id=order.cost_centre_id,
                posting_date=close_date,
                ref_number=order.order_number,
                narration=f"Close WIP Variance for {order.order_number}",
                debits=debits,
                credits=credits,
                idempotency_key=f"mfg-close-{order.id}",
                request_id=request_id,
                ip_address=ip_address,
            )
            order.close_voucher_id = v_id
            order.total_variance_closed = _q4(order.total_variance_closed + rem_wip)
            order.wip_balance = Decimal("0.0000")

        order.status = "CLOSED"
        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="manufacturing.order.closed",
            entity_type="production_order",
            entity_id=str(order.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"variance_closed": str(rem_wip)},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _to_order_response(db, company.id, _load_order(db, organization_id=ctx.organization.id, company_id=company.id, order_id=order_id))


def get_wip_job_costing_report(db: Session, *, ctx: TenantContext, company: Company) -> WipJobCostingReportResponse:
    orders = list(
        db.scalars(
            select(ProductionOrder)
            .options(joinedload(ProductionOrder.components))
            .where(ProductionOrder.organization_id == ctx.organization.id, ProductionOrder.company_id == company.id)
            .order_by(ProductionOrder.order_date.desc(), ProductionOrder.order_number.desc())
        )
        .unique()
        .all()
    )
    items = {i.id: i for i in db.scalars(select(StockItem).where(StockItem.company_id == company.id)).all()}
    centres = {cc.id: cc for cc in db.scalars(select(CostCentre).where(CostCentre.company_id == company.id)).all()}

    wip_ledger_ids: set[uuid.UUID] = {o.wip_ledger_id for o in orders}
    mfg_settings = get_or_init_mfg_settings(db, organization_id=ctx.organization.id, company=company)
    if mfg_settings.default_wip_ledger_id:
        wip_ledger_ids.add(mfg_settings.default_wip_ledger_id)

    total_sub = Decimal("0.0000")
    rows: list[WipJobCostingRow] = []
    for o in orders:
        fg = items.get(o.finished_item_id)
        cc = centres.get(o.cost_centre_id) if o.cost_centre_id else None
        planned_qty = sum((c.planned_qty for c in o.components), Decimal("0.0000"))
        issued_qty = sum((c.issued_qty for c in o.components), Decimal("0.0000"))
        total_sub = _q4(total_sub + o.wip_balance)
        rows.append(
            WipJobCostingRow(
                order_id=o.id,
                order_number=o.order_number,
                order_date=o.order_date,
                status=o.status,  # type: ignore[arg-type]
                finished_item_sku=fg.sku if fg else "",
                finished_item_name=fg.name if fg else "",
                cost_centre_id=o.cost_centre_id,
                cost_centre_code=cc.code if cc else None,
                planned_quantity=str(_q4(o.planned_quantity)),
                produced_quantity=str(_q4(o.produced_quantity)),
                material_cost=str(_q4(o.total_material_issued_cost)),
                labour_cost=str(_q4(o.total_labour_cost)),
                overhead_cost=str(_q4(o.total_overhead_cost)),
                scrap_credit=str(_q4(o.total_scrap_credit)),
                wastage_cost=str(_q4(o.total_wastage_cost)),
                finished_cost=str(_q4(o.total_finished_cost)),
                unit_finished_cost=str(_q4(o.unit_finished_cost)),
                wip_balance=str(_q4(o.wip_balance)),
                planned_vs_issued_qty_variance=str(_q4(issued_qty - planned_qty)),
            )
        )

    gl_wip = Decimal("0.0000")
    if wip_ledger_ids:
        ob_rows = db.scalars(
            select(LedgerOpeningBalance).where(
                LedgerOpeningBalance.company_id == company.id,
                LedgerOpeningBalance.ledger_id.in_(wip_ledger_ids),
            )
        ).all()
        for ob in ob_rows:
            gl_wip += _q4(ob.amount if ob.direction == "DEBIT" else -ob.amount)
        je_dr, je_cr = db.execute(
            select(
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            ).where(JournalEntry.company_id == company.id, JournalEntry.ledger_id.in_(wip_ledger_ids))
        ).one()
        gl_wip = _q4(gl_wip + Decimal(str(je_dr)) - Decimal(str(je_cr)))

    diff = _q4(total_sub - gl_wip)
    return WipJobCostingReportResponse(
        company_id=company.id,
        currency_code=company.base_currency,
        orders=rows,
        total_wip_subledger=str(total_sub),
        gl_wip_closing_balance=str(gl_wip),
        gl_difference=str(diff),
        reconciled=(diff == Decimal("0.0000")),
    )
