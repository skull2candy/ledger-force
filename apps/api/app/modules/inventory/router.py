"""FastAPI endpoints for Inventory Masters, Stock Documents, BOMs, Valuation, Ageing & Reconciliation."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Header, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session, joinedload

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.modules.companies.service import get_authorized_company
from app.modules.inventory.models import (
    BillOfMaterial,
    BomComponent,
    Godown,
    InventoryDocument,
    InventoryDocumentLine,
    StockBatch,
    StockCategory,
    StockGroup,
    StockItem,
    StockMovement,
    StockSerialNumber,
    UnitConversion,
    UnitOfMeasure,
)
from app.modules.inventory.schemas import (
    BomComponentResponse,
    BomCreateRequest,
    BomResponse,
    GodownCreateRequest,
    GodownResponse,
    InventoryAgeingRow,
    InventoryDocumentCreateRequest,
    InventoryDocumentLineResponse,
    InventoryDocumentResponse,
    InventoryDocumentType,
    InventoryGlReconciliationResponse,
    InventorySettingsResponse,
    InventorySettingsUpsertRequest,
    StockBalanceSummaryRow,
    StockCategoryCreateRequest,
    StockCategoryResponse,
    StockGroupCreateRequest,
    StockGroupResponse,
    StockItemCreateRequest,
    StockItemResponse,
    StockMovementRow,
    StockSerialRow,
    UnitConversionCreateRequest,
    UnitConversionResponse,
    UnitCreateRequest,
    UnitResponse,
)
from app.modules.inventory.service import (
    _load_document,
    _parse_serials,
    create_bom,
    create_godown,
    create_inventory_document,
    create_stock_category,
    create_stock_group,
    create_stock_item,
    create_unit,
    create_unit_conversion,
    get_inventory_ageing,
    get_inventory_gl_reconciliation,
    get_or_init_inventory_settings,
    get_stock_summary,
    post_inventory_document,
    reverse_inventory_document,
    upsert_inventory_settings,
)

router = APIRouter(tags=["inventory"])


class ReverseInventoryDocumentRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


def _serialize_item(item: StockItem) -> StockItemResponse:
    return StockItemResponse(
        id=item.id,
        company_id=item.company_id,
        sku=item.sku,
        name=item.name,
        description=item.description,
        stock_group_id=item.stock_group_id,
        stock_group_name=item.stock_group.name if item.stock_group else None,
        stock_category_id=item.stock_category_id,
        stock_category_name=item.stock_category.name if item.stock_category else None,
        base_unit_id=item.base_unit_id,
        base_unit_symbol=item.base_unit.symbol,
        hsn_sac_id=item.hsn_sac_id,
        item_type=item.item_type,  # type: ignore[arg-type]
        valuation_method=item.valuation_method,  # type: ignore[arg-type]
        negative_stock_policy=item.negative_stock_policy,  # type: ignore[arg-type]
        track_batches=item.track_batches,
        track_expiry=item.track_expiry,
        track_serials=item.track_serials,
        reorder_level=str(item.reorder_level),
        reorder_quantity=str(item.reorder_quantity),
        standard_cost=str(item.standard_cost),
        standard_selling_price=str(item.standard_selling_price),
        inventory_asset_ledger_id=item.inventory_asset_ledger_id,
        cogs_ledger_id=item.cogs_ledger_id,
        is_active=item.is_active,
    )


def _serialize_bom(bom: BillOfMaterial) -> BomResponse:
    return BomResponse(
        id=bom.id,
        company_id=bom.company_id,
        bom_code=bom.bom_code,
        name=bom.name,
        version=bom.version,
        finished_item_id=bom.finished_item_id,
        finished_sku=bom.finished_item.sku,
        finished_name=bom.finished_item.name,
        output_quantity=str(bom.output_quantity),
        output_unit_id=bom.output_unit_id,
        output_unit_symbol=bom.output_unit.symbol,
        default_godown_id=bom.default_godown_id,
        additional_cost_per_batch=str(bom.additional_cost_per_batch),
        notes=bom.notes,
        is_active=bom.is_active,
        components=[
            BomComponentResponse(
                id=c.id,
                line_number=c.line_number,
                component_item_id=c.component_item_id,
                component_sku=c.component_item.sku,
                component_name=c.component_item.name,
                quantity_per_batch=str(c.quantity_per_batch),
                unit_id=c.unit_id,
                unit_symbol=c.unit.symbol,
                scrap_percent=str(c.scrap_percent),
                default_godown_id=c.default_godown_id,
            )
            for c in bom.components
        ],
    )


def _serialize_document(doc: InventoryDocument) -> InventoryDocumentResponse:
    return InventoryDocumentResponse(
        id=doc.id,
        company_id=doc.company_id,
        financial_year_id=doc.financial_year_id,
        branch_id=doc.branch_id,
        document_type=doc.document_type,  # type: ignore[arg-type]
        document_number=doc.document_number,
        status=doc.status,
        document_date=doc.document_date,
        reference_number=doc.reference_number,
        bom_id=doc.bom_id,
        production_batches=str(doc.production_batches) if doc.production_batches is not None else None,
        additional_manufacturing_cost=str(doc.additional_manufacturing_cost),
        voucher_id=doc.voucher_id,
        reversed_document_id=doc.reversed_document_id,
        notes=doc.notes,
        total_in_value=str(doc.total_in_value),
        total_out_value=str(doc.total_out_value),
        lines=[
            InventoryDocumentLineResponse(
                id=l.id,
                line_number=l.line_number,
                line_role=l.line_role,  # type: ignore[arg-type]
                item_id=l.item_id,
                item_sku=l.item.sku,
                item_name=l.item.name,
                source_godown_id=l.source_godown_id,
                destination_godown_id=l.destination_godown_id,
                batch_id=l.batch_id,
                batch_number=l.batch_number,
                mfg_date=l.mfg_date,
                expiry_date=l.expiry_date,
                serial_numbers=_parse_serials(l.serial_numbers_json),
                txn_quantity=str(l.txn_quantity),
                txn_unit_id=l.txn_unit_id,
                txn_unit_symbol=l.txn_unit.symbol,
                conversion_factor=str(l.conversion_factor),
                base_quantity=str(l.base_quantity),
                unit_cost=str(l.unit_cost),
                total_cost=str(l.total_cost),
                physical_counted_qty=str(l.physical_counted_qty) if l.physical_counted_qty is not None else None,
                book_qty_snapshot=str(l.book_qty_snapshot) if l.book_qty_snapshot is not None else None,
                variance_qty=str(l.variance_qty) if l.variance_qty is not None else None,
                adjustment_reason=l.adjustment_reason,
            )
            for l in doc.lines
        ],
        created_at=doc.created_at,
    )


@router.get("/companies/{company_id}/inventory/settings", response_model=InventorySettingsResponse)
def get_settings(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> InventorySettingsResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    s = get_or_init_inventory_settings(db, organization_id=ctx.organization.id, company=company)
    return InventorySettingsResponse(
        id=s.id,
        company_id=s.company_id,
        default_valuation_method=s.default_valuation_method,  # type: ignore[arg-type]
        negative_stock_policy=s.negative_stock_policy,  # type: ignore[arg-type]
        inventory_gl_mode=s.inventory_gl_mode,  # type: ignore[arg-type]
        default_inventory_asset_ledger_id=s.default_inventory_asset_ledger_id,
        default_cogs_ledger_id=s.default_cogs_ledger_id,
        default_stock_adjustment_ledger_id=s.default_stock_adjustment_ledger_id,
        default_manufacturing_wip_ledger_id=s.default_manufacturing_wip_ledger_id,
        default_opening_stock_equity_ledger_id=s.default_opening_stock_equity_ledger_id,
    )


@router.put("/companies/{company_id}/inventory/settings", response_model=InventorySettingsResponse)
def update_settings(
    company_id: uuid.UUID,
    payload: InventorySettingsUpsertRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:write")),
) -> InventorySettingsResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    s = upsert_inventory_settings(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return InventorySettingsResponse(
        id=s.id,
        company_id=s.company_id,
        default_valuation_method=s.default_valuation_method,  # type: ignore[arg-type]
        negative_stock_policy=s.negative_stock_policy,  # type: ignore[arg-type]
        inventory_gl_mode=s.inventory_gl_mode,  # type: ignore[arg-type]
        default_inventory_asset_ledger_id=s.default_inventory_asset_ledger_id,
        default_cogs_ledger_id=s.default_cogs_ledger_id,
        default_stock_adjustment_ledger_id=s.default_stock_adjustment_ledger_id,
        default_manufacturing_wip_ledger_id=s.default_manufacturing_wip_ledger_id,
        default_opening_stock_equity_ledger_id=s.default_opening_stock_equity_ledger_id,
    )


@router.get("/companies/{company_id}/inventory/stock-groups", response_model=list[StockGroupResponse])
def list_groups(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[StockGroupResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = db.scalars(
        select(StockGroup).where(StockGroup.company_id == company.id).order_by(asc(StockGroup.code))
    ).all()
    return [
        StockGroupResponse(
            id=r.id,
            company_id=r.company_id,
            parent_id=r.parent_id,
            code=r.code,
            name=r.name,
            description=r.description,
            is_active=r.is_active,
        )
        for r in rows
    ]


@router.post("/companies/{company_id}/inventory/stock-groups", response_model=StockGroupResponse, status_code=status.HTTP_201_CREATED)
def add_group(
    company_id: uuid.UUID,
    payload: StockGroupCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:write")),
) -> StockGroupResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    r = create_stock_group(db, ctx=ctx, company=company, payload=payload)
    return StockGroupResponse(
        id=r.id, company_id=r.company_id, parent_id=r.parent_id, code=r.code, name=r.name, description=r.description, is_active=r.is_active
    )


@router.get("/companies/{company_id}/inventory/stock-categories", response_model=list[StockCategoryResponse])
def list_categories(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[StockCategoryResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = db.scalars(
        select(StockCategory).where(StockCategory.company_id == company.id).order_by(asc(StockCategory.code))
    ).all()
    return [
        StockCategoryResponse(
            id=r.id, company_id=r.company_id, code=r.code, name=r.name, description=r.description, is_active=r.is_active
        )
        for r in rows
    ]


@router.post("/companies/{company_id}/inventory/stock-categories", response_model=StockCategoryResponse, status_code=status.HTTP_201_CREATED)
def add_category(
    company_id: uuid.UUID,
    payload: StockCategoryCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:write")),
) -> StockCategoryResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    r = create_stock_category(db, ctx=ctx, company=company, payload=payload)
    return StockCategoryResponse(
        id=r.id, company_id=r.company_id, code=r.code, name=r.name, description=r.description, is_active=r.is_active
    )


@router.get("/companies/{company_id}/inventory/units", response_model=list[UnitResponse])
def list_units(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[UnitResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = db.scalars(
        select(UnitOfMeasure).where(UnitOfMeasure.company_id == company.id).order_by(asc(UnitOfMeasure.symbol))
    ).all()
    return [
        UnitResponse(
            id=u.id, company_id=u.company_id, symbol=u.symbol, formal_name=u.formal_name, uqc=u.uqc, decimal_places=u.decimal_places, is_active=u.is_active
        )
        for u in rows
    ]


@router.post("/companies/{company_id}/inventory/units", response_model=UnitResponse, status_code=status.HTTP_201_CREATED)
def add_unit(
    company_id: uuid.UUID,
    payload: UnitCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:write")),
) -> UnitResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    u = create_unit(db, ctx=ctx, company=company, payload=payload)
    return UnitResponse(
        id=u.id, company_id=u.company_id, symbol=u.symbol, formal_name=u.formal_name, uqc=u.uqc, decimal_places=u.decimal_places, is_active=u.is_active
    )


@router.get("/companies/{company_id}/inventory/unit-conversions", response_model=list[UnitConversionResponse])
def list_conversions(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[UnitConversionResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = db.scalars(
        select(UnitConversion)
        .options(joinedload(UnitConversion.from_unit), joinedload(UnitConversion.to_unit))
        .where(UnitConversion.company_id == company.id)
    ).all()
    return [
        UnitConversionResponse(
            id=c.id,
            company_id=c.company_id,
            item_id=c.item_id,
            from_unit_id=c.from_unit_id,
            from_unit_symbol=c.from_unit.symbol,
            to_unit_id=c.to_unit_id,
            to_unit_symbol=c.to_unit.symbol,
            factor=str(c.factor),
            is_active=c.is_active,
        )
        for c in rows
    ]


@router.post("/companies/{company_id}/inventory/unit-conversions", response_model=UnitConversionResponse, status_code=status.HTTP_201_CREATED)
def add_conversion(
    company_id: uuid.UUID,
    payload: UnitConversionCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:write")),
) -> UnitConversionResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    c = create_unit_conversion(db, ctx=ctx, company=company, payload=payload)
    return UnitConversionResponse(
        id=c.id,
        company_id=c.company_id,
        item_id=c.item_id,
        from_unit_id=c.from_unit_id,
        from_unit_symbol=c.from_unit.symbol,
        to_unit_id=c.to_unit_id,
        to_unit_symbol=c.to_unit.symbol,
        factor=str(c.factor),
        is_active=c.is_active,
    )


@router.get("/companies/{company_id}/inventory/godowns", response_model=list[GodownResponse])
def list_godowns(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[GodownResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = db.scalars(
        select(Godown).where(Godown.company_id == company.id).order_by(asc(Godown.code))
    ).all()
    return [
        GodownResponse(
            id=g.id, company_id=g.company_id, branch_id=g.branch_id, parent_id=g.parent_id, code=g.code, name=g.name, address=g.address, state_code=g.state_code, is_default=g.is_default, is_active=g.is_active
        )
        for g in rows
    ]


@router.post("/companies/{company_id}/inventory/godowns", response_model=GodownResponse, status_code=status.HTTP_201_CREATED)
def add_godown(
    company_id: uuid.UUID,
    payload: GodownCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:write")),
) -> GodownResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    g = create_godown(db, ctx=ctx, company=company, payload=payload)
    return GodownResponse(
        id=g.id, company_id=g.company_id, branch_id=g.branch_id, parent_id=g.parent_id, code=g.code, name=g.name, address=g.address, state_code=g.state_code, is_default=g.is_default, is_active=g.is_active
    )


@router.get("/companies/{company_id}/inventory/items", response_model=list[StockItemResponse])
def list_items(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[StockItemResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = db.scalars(
        select(StockItem)
        .options(joinedload(StockItem.stock_group), joinedload(StockItem.stock_category), joinedload(StockItem.base_unit))
        .where(StockItem.company_id == company.id)
        .order_by(asc(StockItem.sku))
    ).all()
    return [_serialize_item(i) for i in rows]


@router.post("/companies/{company_id}/inventory/items", response_model=StockItemResponse, status_code=status.HTTP_201_CREATED)
def add_item(
    company_id: uuid.UUID,
    payload: StockItemCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:write")),
) -> StockItemResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    item = create_stock_item(db, ctx=ctx, company=company, payload=payload)
    return _serialize_item(item)


@router.get("/companies/{company_id}/inventory/serials", response_model=list[StockSerialRow])
def list_serials(
    company_id: uuid.UUID,
    item_id: uuid.UUID | None = Query(default=None),
    godown_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[StockSerialRow]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    stmt = (
        select(StockSerialNumber, StockItem, StockBatch, Godown)
        .join(StockItem, StockSerialNumber.item_id == StockItem.id)
        .outerjoin(StockBatch, StockSerialNumber.batch_id == StockBatch.id)
        .outerjoin(Godown, StockSerialNumber.current_godown_id == Godown.id)
        .where(StockSerialNumber.company_id == company.id)
        .order_by(asc(StockItem.sku), asc(StockSerialNumber.serial_number))
    )
    if item_id is not None:
        stmt = stmt.where(StockSerialNumber.item_id == item_id)
    if godown_id is not None:
        stmt = stmt.where(StockSerialNumber.current_godown_id == godown_id)
    rows = db.execute(stmt).all()
    return [
        StockSerialRow(
            id=ser.id,
            item_id=item.id,
            sku=item.sku,
            item_name=item.name,
            serial_number=ser.serial_number,
            batch_number=batch.batch_number if batch else None,
            godown_id=gd.id if gd else None,
            godown_name=gd.name if gd else None,
            status=ser.status,
            unit_cost=str(ser.unit_cost),
        )
        for ser, item, batch, gd in rows
    ]


@router.get("/companies/{company_id}/inventory/boms", response_model=list[BomResponse])
def list_boms(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[BomResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    boms = (
        db.scalars(
            select(BillOfMaterial)
            .options(
                joinedload(BillOfMaterial.finished_item),
                joinedload(BillOfMaterial.output_unit),
                joinedload(BillOfMaterial.components).joinedload(BomComponent.component_item),
                joinedload(BillOfMaterial.components).joinedload(BomComponent.unit),
            )
            .where(BillOfMaterial.company_id == company.id)
            .order_by(asc(BillOfMaterial.bom_code), desc(BillOfMaterial.version))
        )
        .unique()
        .all()
    )
    return [_serialize_bom(b) for b in boms]


@router.post("/companies/{company_id}/inventory/boms", response_model=BomResponse, status_code=status.HTTP_201_CREATED)
def add_bom(
    company_id: uuid.UUID,
    payload: BomCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:write")),
) -> BomResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    bom = create_bom(db, ctx=ctx, company=company, payload=payload)
    return _serialize_bom(bom)


@router.get("/companies/{company_id}/inventory/documents", response_model=list[InventoryDocumentResponse])
def list_documents(
    company_id: uuid.UUID,
    document_type: InventoryDocumentType | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[InventoryDocumentResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    stmt = (
        select(InventoryDocument)
        .options(
            joinedload(InventoryDocument.lines).joinedload(InventoryDocumentLine.item),
            joinedload(InventoryDocument.lines).joinedload(InventoryDocumentLine.txn_unit),
        )
        .where(InventoryDocument.company_id == company.id)
        .order_by(desc(InventoryDocument.document_date), desc(InventoryDocument.created_at))
    )
    if document_type is not None:
        stmt = stmt.where(InventoryDocument.document_type == document_type)
    docs = db.scalars(stmt).unique().all()
    return [_serialize_document(d) for d in docs]


@router.get("/companies/{company_id}/inventory/documents/{document_id}", response_model=InventoryDocumentResponse)
def get_document(
    company_id: uuid.UUID,
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> InventoryDocumentResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    doc = _load_document(db, organization_id=ctx.organization.id, company_id=company.id, document_id=document_id)
    return _serialize_document(doc)


@router.post("/companies/{company_id}/inventory/documents", response_model=InventoryDocumentResponse, status_code=status.HTTP_201_CREATED)
def add_document(
    company_id: uuid.UUID,
    payload: InventoryDocumentCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:write")),
) -> InventoryDocumentResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    doc = create_inventory_document(db, ctx=ctx, company=company, payload=payload, idempotency_key=idempotency_key)
    return _serialize_document(doc)


@router.post("/companies/{company_id}/inventory/documents/{document_id}/post", response_model=InventoryDocumentResponse)
def post_document(
    company_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:post")),
) -> InventoryDocumentResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    doc = post_inventory_document(
        db,
        ctx=ctx,
        company=company,
        document_id=document_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_document(doc)


@router.post("/companies/{company_id}/inventory/documents/{document_id}/reverse", response_model=InventoryDocumentResponse)
def reverse_document(
    company_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: ReverseInventoryDocumentRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:adjust")),
) -> InventoryDocumentResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    doc = reverse_inventory_document(
        db,
        ctx=ctx,
        company=company,
        document_id=document_id,
        reason=payload.reason,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_document(doc)


@router.get("/companies/{company_id}/inventory/reports/stock-summary", response_model=list[StockBalanceSummaryRow])
def stock_summary_report(
    company_id: uuid.UUID,
    godown_id: uuid.UUID | None = Query(default=None),
    below_reorder_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[StockBalanceSummaryRow]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_stock_summary(db, ctx=ctx, company=company, godown_id=godown_id, below_reorder_only=below_reorder_only)


@router.get("/companies/{company_id}/inventory/reports/movements", response_model=list[StockMovementRow])
def stock_movements_report(
    company_id: uuid.UUID,
    item_id: uuid.UUID | None = Query(default=None),
    godown_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[StockMovementRow]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    stmt = (
        select(StockMovement)
        .options(
            joinedload(StockMovement.item),
            joinedload(StockMovement.godown),
            joinedload(StockMovement.batch),
            joinedload(StockMovement.txn_unit),
        )
        .where(StockMovement.company_id == company.id)
        .order_by(desc(StockMovement.movement_date), desc(StockMovement.created_at))
    )
    if item_id is not None:
        stmt = stmt.where(StockMovement.item_id == item_id)
    if godown_id is not None:
        stmt = stmt.where(StockMovement.godown_id == godown_id)
    if from_date is not None:
        stmt = stmt.where(StockMovement.movement_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(StockMovement.movement_date <= to_date)
    rows = db.scalars(stmt).all()
    return [
        StockMovementRow(
            id=m.id,
            movement_date=m.movement_date,
            source_type=m.source_type,
            source_id=m.source_id,
            source_number=m.source_number,
            movement_type=m.movement_type,
            direction=m.direction,
            item_id=m.item_id,
            sku=m.item.sku,
            item_name=m.item.name,
            godown_id=m.godown_id,
            godown_name=m.godown.name,
            batch_number=m.batch.batch_number if m.batch else None,
            serial_numbers=_parse_serials(m.serial_numbers_json),
            txn_quantity=str(m.txn_quantity),
            txn_unit_symbol=m.txn_unit.symbol,
            conversion_factor=str(m.conversion_factor),
            base_quantity=str(m.base_quantity),
            unit_cost=str(m.unit_cost),
            total_cost=str(m.total_cost),
            running_qty_after=str(m.running_qty_after),
            running_value_after=str(m.running_value_after),
            warning_flags=m.warning_flags,
            voucher_id=m.voucher_id,
        )
        for m in rows
    ]


@router.get("/companies/{company_id}/inventory/reports/ageing", response_model=list[InventoryAgeingRow])
def inventory_ageing_report(
    company_id: uuid.UUID,
    as_of_date: date = Query(...),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> list[InventoryAgeingRow]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_inventory_ageing(db, ctx=ctx, company=company, as_of_date=as_of_date)


@router.get("/companies/{company_id}/inventory/reports/reconciliation", response_model=InventoryGlReconciliationResponse)
def inventory_reconciliation_report(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("inventory:read")),
) -> InventoryGlReconciliationResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_inventory_gl_reconciliation(db, ctx=ctx, company=company)
