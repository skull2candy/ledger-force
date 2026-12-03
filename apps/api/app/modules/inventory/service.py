"""Inventory Management business logic: FIFO/Weighted Avg costing, Batch/Serial, BOM & GL integration."""

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import json
import re
import uuid

from fastapi import status
from sqlalchemy import asc, desc, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.modules.companies.models import Branch, Company, FinancialYear
from app.modules.gst.models import GstInvoice, HsnSacCode
from app.modules.inventory.models import (
    BillOfMaterial,
    BomComponent,
    Godown,
    InventoryCompanySettings,
    InventoryCostAllocation,
    InventoryCostLayer,
    InventoryDocument,
    InventoryDocumentLine,
    InventoryDocumentSequence,
    StockBalance,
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
    BomCreateRequest,
    GodownCreateRequest,
    InventoryAgeingRow,
    InventoryDocumentCreateRequest,
    InventoryDocumentLineInput,
    InventoryGlReconciliationResponse,
    InventorySettingsUpsertRequest,
    StockBalanceSummaryRow,
    StockCategoryCreateRequest,
    StockGroupCreateRequest,
    StockItemCreateRequest,
    UnitConversionCreateRequest,
    UnitCreateRequest,
)
from app.modules.ledger.models import JournalEntry
from app.modules.ledger.schemas import VoucherCreateRequest, VoucherLineInput
from app.modules.ledger.service import create_draft_voucher, post_voucher, reverse_voucher
from app.modules.masters.models import Ledger

INV_DOC_PREFIXES: dict[str, str] = {
    "OPENING_STOCK": "OPS",
    "STOCK_RECEIPT": "GRN",
    "STOCK_ISSUE": "MIS",
    "STOCK_TRANSFER": "STR",
    "STOCK_ADJUSTMENT": "ADJ",
    "PHYSICAL_VERIFICATION": "PHY",
    "STOCK_JOURNAL": "STJ",
    "MANUFACTURING_JOURNAL": "MFG",
}


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _q6(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def _is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


def _fy_tag(fy: FinancialYear) -> str:
    years = re.findall(r"\d{4}", fy.label)
    if len(years) >= 2:
        return f"{years[0][-2:]}-{years[1][-2:]}"
    return f"{fy.start_date.strftime('%y')}-{fy.end_date.strftime('%y')}"


def _validate_company_ledger(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    ledger_id: uuid.UUID | None,
    field_name: str,
) -> Ledger | None:
    if ledger_id is None:
        return None
    ledger = db.scalar(
        select(Ledger).where(
            Ledger.id == ledger_id,
            Ledger.organization_id == organization_id,
            Ledger.company_id == company_id,
            Ledger.status == "ACTIVE",
        )
    )
    if ledger is None:
        raise AppError(
            code="LEDGER_NOT_FOUND",
            message=f"Configured ledger for '{field_name}' not found or inactive.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return ledger


def _resolve_fy(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company: Company,
    financial_year_id: uuid.UUID | None,
    session_fy_id: uuid.UUID | None,
    doc_date: date,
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
        if fy is None:
            raise AppError(
                code="FINANCIAL_YEAR_NOT_FOUND",
                message="Financial year not found for this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return fy

    fy = db.scalar(
        select(FinancialYear).where(
            FinancialYear.organization_id == organization_id,
            FinancialYear.company_id == company.id,
            FinancialYear.start_date <= doc_date,
            FinancialYear.end_date >= doc_date,
        )
    )
    if fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message=f"No financial year covers date {doc_date.isoformat()}.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return fy


def get_or_init_inventory_settings(
    db: Session, *, organization_id: uuid.UUID, company: Company
) -> InventoryCompanySettings:
    settings = db.scalar(
        select(InventoryCompanySettings).where(
            InventoryCompanySettings.organization_id == organization_id,
            InventoryCompanySettings.company_id == company.id,
        )
    )
    if settings is None:
        settings = InventoryCompanySettings(
            organization_id=organization_id,
            company_id=company.id,
            default_valuation_method="FIFO",
            negative_stock_policy="BLOCK",
            inventory_gl_mode="PERPETUAL",
        )
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def upsert_inventory_settings(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: InventorySettingsUpsertRequest,
    request_id: str | None,
    ip_address: str | None,
) -> InventoryCompanySettings:
    for fname, lid in (
        ("default_inventory_asset_ledger_id", payload.default_inventory_asset_ledger_id),
        ("default_cogs_ledger_id", payload.default_cogs_ledger_id),
        ("default_stock_adjustment_ledger_id", payload.default_stock_adjustment_ledger_id),
        ("default_manufacturing_wip_ledger_id", payload.default_manufacturing_wip_ledger_id),
        ("default_opening_stock_equity_ledger_id", payload.default_opening_stock_equity_ledger_id),
    ):
        _validate_company_ledger(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            ledger_id=lid,
            field_name=fname,
        )

    settings = get_or_init_inventory_settings(
        db, organization_id=ctx.organization.id, company=company
    )
    settings.default_valuation_method = payload.default_valuation_method
    settings.negative_stock_policy = payload.negative_stock_policy
    settings.inventory_gl_mode = payload.inventory_gl_mode
    settings.default_inventory_asset_ledger_id = payload.default_inventory_asset_ledger_id
    settings.default_cogs_ledger_id = payload.default_cogs_ledger_id
    settings.default_stock_adjustment_ledger_id = payload.default_stock_adjustment_ledger_id
    settings.default_manufacturing_wip_ledger_id = payload.default_manufacturing_wip_ledger_id
    settings.default_opening_stock_equity_ledger_id = payload.default_opening_stock_equity_ledger_id

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="inventory.settings.updated",
        entity_type="inventory_company_settings",
        entity_id=str(settings.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "default_valuation_method": settings.default_valuation_method,
            "negative_stock_policy": settings.negative_stock_policy,
            "inventory_gl_mode": settings.inventory_gl_mode,
        },
    )
    db.commit()
    db.refresh(settings)
    return settings


def create_stock_group(
    db: Session, *, ctx: TenantContext, company: Company, payload: StockGroupCreateRequest
) -> StockGroup:
    dup = db.scalar(
        select(StockGroup).where(StockGroup.company_id == company.id, StockGroup.code == payload.code)
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_STOCK_GROUP",
            message=f"Stock group code '{payload.code}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if payload.parent_id is not None:
        parent = db.scalar(
            select(StockGroup).where(
                StockGroup.id == payload.parent_id,
                StockGroup.organization_id == ctx.organization.id,
                StockGroup.company_id == company.id,
            )
        )
        if parent is None:
            raise AppError(code="STOCK_GROUP_NOT_FOUND", message="Parent stock group not found.", status_code=404)

    group = StockGroup(
        organization_id=ctx.organization.id,
        company_id=company.id,
        parent_id=payload.parent_id,
        code=payload.code,
        name=payload.name.strip(),
        description=payload.description,
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return group


def create_stock_category(
    db: Session, *, ctx: TenantContext, company: Company, payload: StockCategoryCreateRequest
) -> StockCategory:
    dup = db.scalar(
        select(StockCategory).where(StockCategory.company_id == company.id, StockCategory.code == payload.code)
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_STOCK_CATEGORY",
            message=f"Stock category code '{payload.code}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )
    cat = StockCategory(
        organization_id=ctx.organization.id,
        company_id=company.id,
        code=payload.code,
        name=payload.name.strip(),
        description=payload.description,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def create_unit(
    db: Session, *, ctx: TenantContext, company: Company, payload: UnitCreateRequest
) -> UnitOfMeasure:
    dup = db.scalar(
        select(UnitOfMeasure).where(UnitOfMeasure.company_id == company.id, UnitOfMeasure.symbol == payload.symbol)
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_UOM",
            message=f"Unit symbol '{payload.symbol}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )
    unit = UnitOfMeasure(
        organization_id=ctx.organization.id,
        company_id=company.id,
        symbol=payload.symbol,
        formal_name=payload.formal_name.strip(),
        uqc=payload.uqc,
        decimal_places=payload.decimal_places,
    )
    db.add(unit)
    db.commit()
    db.refresh(unit)
    return unit


def create_unit_conversion(
    db: Session, *, ctx: TenantContext, company: Company, payload: UnitConversionCreateRequest
) -> UnitConversion:
    from_u = db.scalar(
        select(UnitOfMeasure).where(
            UnitOfMeasure.id == payload.from_unit_id,
            UnitOfMeasure.company_id == company.id,
        )
    )
    to_u = db.scalar(
        select(UnitOfMeasure).where(
            UnitOfMeasure.id == payload.to_unit_id,
            UnitOfMeasure.company_id == company.id,
        )
    )
    if from_u is None or to_u is None:
        raise AppError(code="UOM_NOT_FOUND", message="Unit of measure not found in company.", status_code=404)

    if payload.item_id is not None:
        item = db.scalar(
            select(StockItem).where(StockItem.id == payload.item_id, StockItem.company_id == company.id)
        )
        if item is None:
            raise AppError(code="STOCK_ITEM_NOT_FOUND", message="Stock item not found in company.", status_code=404)

    dup = db.scalar(
        select(UnitConversion).where(
            UnitConversion.company_id == company.id,
            UnitConversion.item_id == payload.item_id,
            UnitConversion.from_unit_id == payload.from_unit_id,
            UnitConversion.to_unit_id == payload.to_unit_id,
        )
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_UNIT_CONVERSION",
            message="Conversion rule for this unit pair already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    conv = UnitConversion(
        organization_id=ctx.organization.id,
        company_id=company.id,
        item_id=payload.item_id,
        from_unit_id=payload.from_unit_id,
        to_unit_id=payload.to_unit_id,
        factor=_q6(payload.factor),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return db.scalar(
        select(UnitConversion)
        .options(joinedload(UnitConversion.from_unit), joinedload(UnitConversion.to_unit))
        .where(UnitConversion.id == conv.id)
    )  # type: ignore[return-value]


def create_godown(
    db: Session, *, ctx: TenantContext, company: Company, payload: GodownCreateRequest
) -> Godown:
    dup = db.scalar(
        select(Godown).where(Godown.company_id == company.id, Godown.code == payload.code)
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_GODOWN",
            message=f"Godown code '{payload.code}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if payload.branch_id is not None:
        branch = db.scalar(
            select(Branch).where(
                Branch.id == payload.branch_id,
                Branch.organization_id == ctx.organization.id,
                Branch.company_id == company.id,
            )
        )
        if branch is None:
            raise AppError(code="BRANCH_NOT_FOUND", message="Branch not found in company.", status_code=404)
    if payload.parent_id is not None:
        parent = db.scalar(
            select(Godown).where(Godown.id == payload.parent_id, Godown.company_id == company.id)
        )
        if parent is None:
            raise AppError(code="GODOWN_NOT_FOUND", message="Parent godown not found.", status_code=404)

    if payload.is_default:
        existing_defaults = db.scalars(
            select(Godown).where(Godown.company_id == company.id, Godown.is_default.is_(True))
        ).all()
        for gd in existing_defaults:
            gd.is_default = False

    godown = Godown(
        organization_id=ctx.organization.id,
        company_id=company.id,
        branch_id=payload.branch_id,
        parent_id=payload.parent_id,
        code=payload.code,
        name=payload.name.strip(),
        address=payload.address,
        state_code=payload.state_code,
        is_default=payload.is_default,
    )
    db.add(godown)
    db.commit()
    db.refresh(godown)
    return godown


def create_stock_item(
    db: Session, *, ctx: TenantContext, company: Company, payload: StockItemCreateRequest
) -> StockItem:
    dup = db.scalar(
        select(StockItem).where(StockItem.company_id == company.id, StockItem.sku == payload.sku)
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_SKU",
            message=f"SKU '{payload.sku}' already exists in this company.",
            status_code=status.HTTP_409_CONFLICT,
        )

    uom = db.scalar(
        select(UnitOfMeasure).where(
            UnitOfMeasure.id == payload.base_unit_id,
            UnitOfMeasure.company_id == company.id,
        )
    )
    if uom is None:
        raise AppError(code="UOM_NOT_FOUND", message="Base unit of measure not found.", status_code=404)

    if payload.stock_group_id is not None:
        grp = db.scalar(
            select(StockGroup).where(StockGroup.id == payload.stock_group_id, StockGroup.company_id == company.id)
        )
        if grp is None:
            raise AppError(code="STOCK_GROUP_NOT_FOUND", message="Stock group not found.", status_code=404)
    if payload.stock_category_id is not None:
        cat = db.scalar(
            select(StockCategory).where(
                StockCategory.id == payload.stock_category_id, StockCategory.company_id == company.id
            )
        )
        if cat is None:
            raise AppError(code="STOCK_CATEGORY_NOT_FOUND", message="Stock category not found.", status_code=404)
    if payload.hsn_sac_id is not None:
        hsn = db.scalar(
            select(HsnSacCode).where(HsnSacCode.id == payload.hsn_sac_id, HsnSacCode.company_id == company.id)
        )
        if hsn is None:
            raise AppError(code="HSN_SAC_NOT_FOUND", message="HSN/SAC code not found.", status_code=404)

    _validate_company_ledger(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        ledger_id=payload.inventory_asset_ledger_id,
        field_name="inventory_asset_ledger_id",
    )
    _validate_company_ledger(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        ledger_id=payload.cogs_ledger_id,
        field_name="cogs_ledger_id",
    )

    item = StockItem(
        organization_id=ctx.organization.id,
        company_id=company.id,
        sku=payload.sku,
        name=payload.name.strip(),
        description=payload.description,
        stock_group_id=payload.stock_group_id,
        stock_category_id=payload.stock_category_id,
        base_unit_id=payload.base_unit_id,
        hsn_sac_id=payload.hsn_sac_id,
        item_type=payload.item_type,
        valuation_method=payload.valuation_method,
        negative_stock_policy=payload.negative_stock_policy,
        track_batches=payload.track_batches,
        track_expiry=payload.track_expiry,
        track_serials=payload.track_serials,
        reorder_level=_q4(payload.reorder_level),
        reorder_quantity=_q4(payload.reorder_quantity),
        standard_cost=_q4(payload.standard_cost),
        standard_selling_price=_q4(payload.standard_selling_price),
        inventory_asset_ledger_id=payload.inventory_asset_ledger_id,
        cogs_ledger_id=payload.cogs_ledger_id,
    )
    db.add(item)
    db.commit()
    return db.scalar(
        select(StockItem)
        .options(
            joinedload(StockItem.stock_group),
            joinedload(StockItem.stock_category),
            joinedload(StockItem.base_unit),
        )
        .where(StockItem.id == item.id)
    )  # type: ignore[return-value]


def create_bom(
    db: Session, *, ctx: TenantContext, company: Company, payload: BomCreateRequest
) -> BillOfMaterial:
    dup = db.scalar(
        select(BillOfMaterial).where(
            BillOfMaterial.company_id == company.id,
            BillOfMaterial.bom_code == payload.bom_code,
            BillOfMaterial.version == payload.version,
        )
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_BOM",
            message=f"BOM '{payload.bom_code}' v{payload.version} already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    fin_item = db.scalar(
        select(StockItem).where(StockItem.id == payload.finished_item_id, StockItem.company_id == company.id)
    )
    if fin_item is None:
        raise AppError(code="STOCK_ITEM_NOT_FOUND", message="Finished item not found.", status_code=404)

    out_uom = db.scalar(
        select(UnitOfMeasure).where(UnitOfMeasure.id == payload.output_unit_id, UnitOfMeasure.company_id == company.id)
    )
    if out_uom is None:
        raise AppError(code="UOM_NOT_FOUND", message="BOM output unit not found.", status_code=404)
    _resolve_conversion_factor(db, company_id=company.id, item=fin_item, from_unit_id=out_uom.id)

    components: list[BomComponent] = []
    for idx, comp_in in enumerate(payload.components, start=1):
        comp_item = db.scalar(
            select(StockItem).where(
                StockItem.id == comp_in.component_item_id, StockItem.company_id == company.id
            )
        )
        if comp_item is None:
            raise AppError(
                code="STOCK_ITEM_NOT_FOUND",
                message=f"Component line {idx}: stock item not found.",
                status_code=404,
            )
        if comp_item.id == fin_item.id:
            raise AppError(
                code="BOM_CIRCULAR_COMPONENT",
                message="Finished good cannot list itself directly as a raw component.",
                status_code=422,
            )
        comp_uom = db.scalar(
            select(UnitOfMeasure).where(UnitOfMeasure.id == comp_in.unit_id, UnitOfMeasure.company_id == company.id)
        )
        if comp_uom is None:
            raise AppError(code="UOM_NOT_FOUND", message=f"Component line {idx}: unit not found.", status_code=404)
        _resolve_conversion_factor(db, company_id=company.id, item=comp_item, from_unit_id=comp_uom.id)
        components.append(
            BomComponent(
                organization_id=ctx.organization.id,
                company_id=company.id,
                line_number=idx,
                component_item_id=comp_item.id,
                quantity_per_batch=_q4(comp_in.quantity_per_batch),
                unit_id=comp_uom.id,
                scrap_percent=_q4(comp_in.scrap_percent),
                default_godown_id=comp_in.default_godown_id,
            )
        )

    bom = BillOfMaterial(
        organization_id=ctx.organization.id,
        company_id=company.id,
        bom_code=payload.bom_code,
        name=payload.name.strip(),
        version=payload.version,
        finished_item_id=fin_item.id,
        output_quantity=_q4(payload.output_quantity),
        output_unit_id=out_uom.id,
        default_godown_id=payload.default_godown_id,
        additional_cost_per_batch=_q4(payload.additional_cost_per_batch),
        notes=payload.notes,
        components=components,
    )
    db.add(bom)
    db.commit()
    return _load_bom(db, company_id=company.id, bom_id=bom.id)


def _load_bom(db: Session, *, company_id: uuid.UUID, bom_id: uuid.UUID) -> BillOfMaterial:
    bom = db.scalar(
        select(BillOfMaterial)
        .options(
            joinedload(BillOfMaterial.finished_item),
            joinedload(BillOfMaterial.output_unit),
            joinedload(BillOfMaterial.components).joinedload(BomComponent.component_item),
            joinedload(BillOfMaterial.components).joinedload(BomComponent.unit),
        )
        .where(BillOfMaterial.id == bom_id, BillOfMaterial.company_id == company_id)
    )
    if bom is None:
        raise AppError(code="BOM_NOT_FOUND", message="Bill of Materials not found.", status_code=404)
    return bom


def _resolve_conversion_factor(
    db: Session, *, company_id: uuid.UUID, item: StockItem, from_unit_id: uuid.UUID
) -> Decimal:
    """Resolve exact multiplier converting `from_unit_id` into `item.base_unit_id`."""
    if from_unit_id == item.base_unit_id:
        return Decimal("1.000000")

    direct = db.scalar(
        select(UnitConversion)
        .where(
            UnitConversion.company_id == company_id,
            UnitConversion.from_unit_id == from_unit_id,
            UnitConversion.to_unit_id == item.base_unit_id,
            UnitConversion.is_active.is_(True),
            (UnitConversion.item_id == item.id) | (UnitConversion.item_id.is_(None)),
        )
        .order_by(desc(UnitConversion.item_id.is_not(None)))
    )
    if direct is not None:
        return _q6(direct.factor)

    inverse = db.scalar(
        select(UnitConversion)
        .where(
            UnitConversion.company_id == company_id,
            UnitConversion.from_unit_id == item.base_unit_id,
            UnitConversion.to_unit_id == from_unit_id,
            UnitConversion.is_active.is_(True),
            (UnitConversion.item_id == item.id) | (UnitConversion.item_id.is_(None)),
        )
        .order_by(desc(UnitConversion.item_id.is_not(None)))
    )
    if inverse is not None and inverse.factor > 0:
        return _q6(Decimal("1") / inverse.factor)

    raise AppError(
        code="UNIT_CONVERSION_NOT_FOUND",
        message=f"No unit conversion defined between selected unit and item '{item.sku}' base unit.",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
    )


def _allocate_inv_doc_number(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    fy: FinancialYear,
    document_type: str,
) -> str:
    prefix = INV_DOC_PREFIXES.get(document_type, "INV")
    if _is_postgres(db):
        db.execute(
            pg_insert(InventoryDocumentSequence)
            .values(
                id=uuid.uuid4(),
                organization_id=organization_id,
                company_id=company_id,
                financial_year_id=fy.id,
                document_type=document_type,
                prefix=prefix,
                next_number=1,
                padding=5,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
            .on_conflict_do_nothing(
                index_elements=["company_id", "financial_year_id", "document_type"]
            )
        )
        seq = db.scalar(
            select(InventoryDocumentSequence)
            .where(
                InventoryDocumentSequence.company_id == company_id,
                InventoryDocumentSequence.financial_year_id == fy.id,
                InventoryDocumentSequence.document_type == document_type,
            )
            .with_for_update()
        )
    else:
        seq = db.scalar(
            select(InventoryDocumentSequence).where(
                InventoryDocumentSequence.company_id == company_id,
                InventoryDocumentSequence.financial_year_id == fy.id,
                InventoryDocumentSequence.document_type == document_type,
            )
        )
        if seq is None:
            seq = InventoryDocumentSequence(
                organization_id=organization_id,
                company_id=company_id,
                financial_year_id=fy.id,
                document_type=document_type,
                prefix=prefix,
                next_number=1,
                padding=5,
            )
            db.add(seq)
            db.flush()

    assert seq is not None
    num = seq.next_number
    seq.next_number = num + 1
    db.flush()
    return f"{seq.prefix}/{_fy_tag(fy)}/{num:0{seq.padding}d}"


def _resolve_or_create_batch(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    item: StockItem,
    batch_number: str | None,
    mfg_date: date | None,
    expiry_date: date | None,
    is_inbound: bool,
) -> StockBatch | None:
    clean_batch = (batch_number or "").strip()
    if item.track_batches and not clean_batch:
        raise AppError(
            code="BATCH_NUMBER_REQUIRED",
            message=f"Stock item '{item.sku}' requires a batch/lot number.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if not clean_batch:
        return None

    batch = db.scalar(
        select(StockBatch).where(
            StockBatch.company_id == company_id,
            StockBatch.item_id == item.id,
            StockBatch.batch_number == clean_batch,
        )
    )
    if batch is None:
        if not is_inbound:
            raise AppError(
                code="BATCH_NOT_FOUND",
                message=f"Batch '{clean_batch}' does not exist for item '{item.sku}'.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if item.track_expiry and expiry_date is None:
            raise AppError(
                code="EXPIRY_DATE_REQUIRED",
                message=f"Batch '{clean_batch}' for '{item.sku}' requires an expiry date.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        batch = StockBatch(
            organization_id=organization_id,
            company_id=company_id,
            item_id=item.id,
            batch_number=clean_batch,
            mfg_date=mfg_date,
            expiry_date=expiry_date,
        )
        db.add(batch)
        db.flush()
    else:
        if is_inbound and expiry_date and batch.expiry_date is None:
            batch.expiry_date = expiry_date
        if is_inbound and mfg_date and batch.mfg_date is None:
            batch.mfg_date = mfg_date
    return batch


def _lock_balance(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    item_id: uuid.UUID,
    godown_id: uuid.UUID,
    batch_id: uuid.UUID | None,
) -> StockBalance:
    batch_key = str(batch_id) if batch_id is not None else ""
    if _is_postgres(db):
        db.execute(
            pg_insert(StockBalance)
            .values(
                id=uuid.uuid4(),
                organization_id=organization_id,
                company_id=company_id,
                item_id=item_id,
                godown_id=godown_id,
                batch_id=batch_id,
                batch_key=batch_key,
                qty_on_hand=Decimal("0.0000"),
                avg_unit_cost=Decimal("0.0000"),
                stock_value=Decimal("0.0000"),
                created_at=utcnow(),
                updated_at=utcnow(),
            )
            .on_conflict_do_nothing(
                index_elements=["company_id", "item_id", "godown_id", "batch_key"]
            )
        )
        bal = db.scalar(
            select(StockBalance)
            .where(
                StockBalance.company_id == company_id,
                StockBalance.item_id == item_id,
                StockBalance.godown_id == godown_id,
                StockBalance.batch_key == batch_key,
            )
            .with_for_update()
        )
    else:
        bal = db.scalar(
            select(StockBalance).where(
                StockBalance.company_id == company_id,
                StockBalance.item_id == item_id,
                StockBalance.godown_id == godown_id,
                StockBalance.batch_key == batch_key,
            )
        )
        if bal is None:
            bal = StockBalance(
                organization_id=organization_id,
                company_id=company_id,
                item_id=item_id,
                godown_id=godown_id,
                batch_id=batch_id,
                batch_key=batch_key,
            )
            db.add(bal)
            db.flush()
    assert bal is not None
    return bal


def _parse_serials(serials_json: str | None) -> list[str]:
    if not serials_json:
        return []
    try:
        parsed = json.loads(serials_json)
        return [str(s).strip() for s in parsed if str(s).strip()]
    except Exception:
        return []


def _handle_inbound_serials(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    item: StockItem,
    godown_id: uuid.UUID,
    batch_id: uuid.UUID | None,
    base_qty: Decimal,
    unit_cost: Decimal,
    serial_numbers: list[str],
    movement_id: uuid.UUID,
    allow_reactivate: bool = False,
) -> None:
    if not item.track_serials:
        return
    if base_qty != base_qty.to_integral_value() or len(serial_numbers) != int(base_qty):
        raise AppError(
            code="SERIAL_COUNT_MISMATCH",
            message=f"Item '{item.sku}' requires exact whole base quantity matching {int(base_qty)} serial numbers (received {len(serial_numbers)}).",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if len(set(serial_numbers)) != len(serial_numbers):
        raise AppError(
            code="DUPLICATE_SERIAL_IN_REQUEST",
            message="Duplicate serial numbers specified on the same line.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    for ser in serial_numbers:
        existing = db.scalar(
            select(StockSerialNumber).where(
                StockSerialNumber.company_id == company_id,
                StockSerialNumber.item_id == item.id,
                StockSerialNumber.serial_number == ser,
            )
        )
        if existing is not None:
            if existing.status == "IN_STOCK":
                raise AppError(
                    code="SERIAL_ALREADY_IN_STOCK",
                    message=f"Serial '{ser}' for item '{item.sku}' is already in stock.",
                    status_code=status.HTTP_409_CONFLICT,
                )
            if not allow_reactivate:
                raise AppError(
                    code="DUPLICATE_SERIAL_NUMBER",
                    message=f"Serial '{ser}' already exists for item '{item.sku}'.",
                    status_code=status.HTTP_409_CONFLICT,
                )
            existing.status = "IN_STOCK"
            existing.current_godown_id = godown_id
            existing.batch_id = batch_id
            existing.unit_cost = unit_cost
            existing.last_movement_id = movement_id
        else:
            db.add(
                StockSerialNumber(
                    organization_id=organization_id,
                    company_id=company_id,
                    item_id=item.id,
                    batch_id=batch_id,
                    serial_number=ser,
                    current_godown_id=godown_id,
                    status="IN_STOCK",
                    unit_cost=unit_cost,
                    acquired_movement_id=movement_id,
                    last_movement_id=movement_id,
                )
            )
    db.flush()


def _handle_outbound_serials(
    db: Session,
    *,
    company_id: uuid.UUID,
    item: StockItem,
    godown_id: uuid.UUID,
    batch_id: uuid.UUID | None,
    base_qty: Decimal,
    serial_numbers: list[str],
    movement_id: uuid.UUID,
    target_status: str = "ISSUED",
    transfer_to_godown_id: uuid.UUID | None = None,
) -> None:
    if not item.track_serials:
        return
    if base_qty != base_qty.to_integral_value() or len(serial_numbers) != int(base_qty):
        raise AppError(
            code="SERIAL_COUNT_MISMATCH",
            message=f"Item '{item.sku}' requires {int(base_qty)} serial numbers (got {len(serial_numbers)}).",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if len(set(serial_numbers)) != len(serial_numbers):
        raise AppError(
            code="DUPLICATE_SERIAL_IN_REQUEST",
            message="Duplicate serial numbers on outbound line.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    for ser in serial_numbers:
        rec = db.scalar(
            select(StockSerialNumber).where(
                StockSerialNumber.company_id == company_id,
                StockSerialNumber.item_id == item.id,
                StockSerialNumber.serial_number == ser,
            )
        )
        if rec is None or rec.status != "IN_STOCK" or rec.current_godown_id != godown_id:
            raise AppError(
                code="SERIAL_NOT_AVAILABLE",
                message=f"Serial '{ser}' for '{item.sku}' is not available in the source godown.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if batch_id is not None and rec.batch_id != batch_id:
            raise AppError(
                code="SERIAL_BATCH_MISMATCH",
                message=f"Serial '{ser}' does not belong to selected batch.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if transfer_to_godown_id is not None:
            rec.current_godown_id = transfer_to_godown_id
            rec.status = "IN_STOCK"
        else:
            rec.current_godown_id = None
            rec.status = target_status
        rec.last_movement_id = movement_id
    db.flush()


def _check_reorder_warning(db: Session, *, company_id: uuid.UUID, item: StockItem) -> list[str]:
    if item.reorder_level <= Decimal("0"):
        return []
    total_qty = db.scalar(
        select(func.coalesce(func.sum(StockBalance.qty_on_hand), 0)).where(
            StockBalance.company_id == company_id,
            StockBalance.item_id == item.id,
        )
    )
    if Decimal(str(total_qty or 0)) <= item.reorder_level:
        return ["BELOW_REORDER_LEVEL"]
    return []


def _apply_inbound_movement(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID,
    settings: InventoryCompanySettings,
    source_type: str,
    source_id: uuid.UUID,
    source_number: str,
    source_line_id: uuid.UUID | None,
    movement_date: date,
    movement_type: str,
    item: StockItem,
    godown_id: uuid.UUID,
    batch: StockBatch | None,
    serial_numbers: list[str],
    txn_quantity: Decimal,
    txn_unit_id: uuid.UUID,
    conversion_factor: Decimal,
    base_quantity: Decimal,
    total_cost: Decimal,
    voucher_id: uuid.UUID | None = None,
    allow_reactivate_serials: bool = False,
) -> StockMovement:
    """Apply an inbound movement atomically: update row-locked balance, FIFO layer, and serials."""
    base_qty = _q4(base_quantity)
    in_cost = _q4(total_cost)
    unit_cost = _q4(in_cost / base_qty) if base_qty > 0 else Decimal("0.0000")

    bal = _lock_balance(
        db,
        organization_id=organization_id,
        company_id=company_id,
        item_id=item.id,
        godown_id=godown_id,
        batch_id=batch.id if batch else None,
    )
    prev_qty = bal.qty_on_hand
    new_qty = _q4(prev_qty + base_qty)
    new_val = _q4(bal.stock_value + in_cost)

    layer_remaining_qty = base_qty if prev_qty >= 0 else max(Decimal("0.0000"), new_qty)
    layer_remaining_val = (
        in_cost
        if layer_remaining_qty == base_qty
        else (_q4(new_val) if new_val > 0 else Decimal("0.0000"))
    )

    bal.qty_on_hand = new_qty
    bal.stock_value = new_val
    bal.avg_unit_cost = _q4(new_val / new_qty) if new_qty > 0 else Decimal("0.0000")

    mov = StockMovement(
        organization_id=organization_id,
        company_id=company_id,
        financial_year_id=financial_year_id,
        source_type=source_type,
        source_id=source_id,
        source_number=source_number,
        source_line_id=source_line_id,
        movement_date=movement_date,
        movement_type=movement_type,
        direction="IN",
        item_id=item.id,
        godown_id=godown_id,
        batch_id=batch.id if batch else None,
        serial_numbers_json=json.dumps(serial_numbers) if serial_numbers else None,
        txn_quantity=_q4(txn_quantity),
        txn_unit_id=txn_unit_id,
        conversion_factor=_q6(conversion_factor),
        base_quantity=base_qty,
        unit_cost=unit_cost,
        total_cost=in_cost,
        running_qty_after=new_qty,
        running_value_after=new_val,
        voucher_id=voucher_id,
    )
    db.add(mov)
    db.flush()

    if layer_remaining_qty > 0:
        db.add(
            InventoryCostLayer(
                organization_id=organization_id,
                company_id=company_id,
                item_id=item.id,
                godown_id=godown_id,
                batch_id=batch.id if batch else None,
                batch_key=str(batch.id) if batch else "",
                source_movement_id=mov.id,
                receipt_date=movement_date,
                original_qty=base_qty,
                remaining_qty=layer_remaining_qty,
                unit_cost=unit_cost,
                remaining_value=layer_remaining_val,
            )
        )
        db.flush()

    _handle_inbound_serials(
        db,
        organization_id=organization_id,
        company_id=company_id,
        item=item,
        godown_id=godown_id,
        batch_id=batch.id if batch else None,
        base_qty=base_qty,
        unit_cost=unit_cost,
        serial_numbers=serial_numbers,
        movement_id=mov.id,
        allow_reactivate=allow_reactivate_serials,
    )
    return mov


def _apply_outbound_movement(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID,
    settings: InventoryCompanySettings,
    source_type: str,
    source_id: uuid.UUID,
    source_number: str,
    source_line_id: uuid.UUID | None,
    movement_date: date,
    movement_type: str,
    item: StockItem,
    godown_id: uuid.UUID,
    batch: StockBatch | None,
    serial_numbers: list[str],
    txn_quantity: Decimal,
    txn_unit_id: uuid.UUID,
    conversion_factor: Decimal,
    base_quantity: Decimal,
    voucher_id: uuid.UUID | None = None,
    serial_target_status: str = "ISSUED",
    transfer_to_godown_id: uuid.UUID | None = None,
) -> StockMovement:
    """Apply an outbound movement atomically using FIFO or Weighted Average valuation & negative stock guard."""
    base_qty = _q4(base_quantity)
    batch_key = str(batch.id) if batch else ""

    bal = _lock_balance(
        db,
        organization_id=organization_id,
        company_id=company_id,
        item_id=item.id,
        godown_id=godown_id,
        batch_id=batch.id if batch else None,
    )

    warnings: list[str] = []
    if batch and batch.expiry_date and batch.expiry_date < movement_date:
        warnings.append("EXPIRED_BATCH_WARNING")

    effective_policy = (
        settings.negative_stock_policy
        if item.negative_stock_policy == "INHERIT"
        else item.negative_stock_policy
    )
    if bal.qty_on_hand < base_qty:
        if effective_policy == "BLOCK":
            raise AppError(
                code="INSUFFICIENT_STOCK",
                message=f"Insufficient stock for SKU '{item.sku}' in selected godown/batch (on hand: {bal.qty_on_hand}, requested: {base_qty}).",
                status_code=status.HTTP_409_CONFLICT,
            )
        if effective_policy == "WARN":
            warnings.append("NEGATIVE_STOCK_WARN")

    # Lock open FIFO/Ageing layers in chronological receipt order
    layer_query = (
        select(InventoryCostLayer)
        .where(
            InventoryCostLayer.company_id == company_id,
            InventoryCostLayer.item_id == item.id,
            InventoryCostLayer.godown_id == godown_id,
            InventoryCostLayer.batch_key == batch_key,
            InventoryCostLayer.remaining_qty > 0,
        )
        .order_by(asc(InventoryCostLayer.receipt_date), asc(InventoryCostLayer.created_at), asc(InventoryCostLayer.id))
    )
    if _is_postgres(db):
        layer_query = layer_query.with_for_update()
    open_layers = list(db.scalars(layer_query).all())

    # Consume physical ageing layers for both FIFO and WEIGHTED_AVG
    need = base_qty
    fifo_cost = Decimal("0.0000")
    alloc_records: list[tuple[InventoryCostLayer, Decimal, Decimal, Decimal]] = []

    for layer in open_layers:
        if need <= 0:
            break
        take = min(need, layer.remaining_qty)
        if take == layer.remaining_qty:
            take_val = layer.remaining_value
        else:
            take_val = _q4(take * layer.unit_cost)
        layer.remaining_qty = _q4(layer.remaining_qty - take)
        layer.remaining_value = _q4(max(Decimal("0.0000"), layer.remaining_value - take_val))
        fifo_cost = _q4(fifo_cost + take_val)
        alloc_records.append((layer, take, layer.unit_cost, take_val))
        need = _q4(need - take)

    fallback_cost = bal.avg_unit_cost if bal.avg_unit_cost > 0 else item.standard_cost
    if item.valuation_method == "FIFO":
        out_cost = _q4(fifo_cost + (need * fallback_cost if need > 0 else Decimal("0.0000")))
    else:
        # Weighted Average Valuation
        if bal.qty_on_hand <= 0:
            out_cost = _q4(base_qty * fallback_cost)
        elif base_qty == bal.qty_on_hand:
            # Exact depletion prevents residual stock value drift
            out_cost = max(Decimal("0.0000"), bal.stock_value)
        elif base_qty < bal.qty_on_hand:
            avg_rate = bal.stock_value / bal.qty_on_hand
            out_cost = _q4(min(bal.stock_value, _q4(base_qty * avg_rate)))
        else:
            covered_val = max(Decimal("0.0000"), bal.stock_value)
            shortfall = _q4(base_qty - bal.qty_on_hand)
            out_cost = _q4(covered_val + shortfall * fallback_cost)

    out_unit_cost = _q4(out_cost / base_qty) if base_qty > 0 else Decimal("0.0000")
    new_qty = _q4(bal.qty_on_hand - base_qty)
    if item.valuation_method == "FIFO":
        remaining_layer_sum = sum((l.remaining_value for l in open_layers), Decimal("0.0000"))
        if new_qty >= 0:
            new_val = _q4(remaining_layer_sum)
        else:
            new_val = _q4(bal.stock_value - out_cost)
    else:
        new_val = _q4(bal.stock_value - out_cost)

    bal.qty_on_hand = new_qty
    bal.stock_value = new_val
    bal.avg_unit_cost = _q4(new_val / new_qty) if new_qty > 0 else (bal.avg_unit_cost if new_qty < 0 else Decimal("0.0000"))

    warnings.extend(_check_reorder_warning(db, company_id=company_id, item=item))

    mov = StockMovement(
        organization_id=organization_id,
        company_id=company_id,
        financial_year_id=financial_year_id,
        source_type=source_type,
        source_id=source_id,
        source_number=source_number,
        source_line_id=source_line_id,
        movement_date=movement_date,
        movement_type=movement_type,
        direction="OUT",
        item_id=item.id,
        godown_id=godown_id,
        batch_id=batch.id if batch else None,
        serial_numbers_json=json.dumps(serial_numbers) if serial_numbers else None,
        txn_quantity=_q4(txn_quantity),
        txn_unit_id=txn_unit_id,
        conversion_factor=_q6(conversion_factor),
        base_quantity=base_qty,
        unit_cost=out_unit_cost,
        total_cost=out_cost,
        running_qty_after=new_qty,
        running_value_after=new_val,
        warning_flags=",".join(warnings) if warnings else None,
        voucher_id=voucher_id,
    )
    db.add(mov)
    db.flush()

    for layer, alloc_qty, l_cost, alloc_val in alloc_records:
        db.add(
            InventoryCostAllocation(
                organization_id=organization_id,
                company_id=company_id,
                out_movement_id=mov.id,
                layer_id=layer.id,
                allocated_qty=alloc_qty,
                unit_cost=l_cost,
                allocated_value=alloc_val,
            )
        )

    _handle_outbound_serials(
        db,
        company_id=company_id,
        item=item,
        godown_id=godown_id,
        batch_id=batch.id if batch else None,
        base_qty=base_qty,
        serial_numbers=serial_numbers,
        movement_id=mov.id,
        target_status=serial_target_status,
        transfer_to_godown_id=transfer_to_godown_id,
    )
    db.flush()
    return mov


def _load_document(
    db: Session, *, organization_id: uuid.UUID, company_id: uuid.UUID, document_id: uuid.UUID
) -> InventoryDocument:
    doc = db.scalar(
        select(InventoryDocument)
        .options(
            joinedload(InventoryDocument.lines).joinedload(InventoryDocumentLine.item),
            joinedload(InventoryDocument.lines).joinedload(InventoryDocumentLine.txn_unit),
        )
        .where(
            InventoryDocument.id == document_id,
            InventoryDocument.organization_id == organization_id,
            InventoryDocument.company_id == company_id,
        )
    )
    if doc is None:
        raise AppError(code="INVENTORY_DOCUMENT_NOT_FOUND", message="Inventory document not found.", status_code=404)
    return doc


def create_inventory_document(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: InventoryDocumentCreateRequest,
    idempotency_key: str | None = None,
) -> InventoryDocument:
    if idempotency_key:
        existing = db.scalar(
            select(InventoryDocument).where(
                InventoryDocument.company_id == company.id,
                InventoryDocument.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return _load_document(
                db, organization_id=ctx.organization.id, company_id=company.id, document_id=existing.id
            )

    fy = _resolve_fy(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=payload.financial_year_id,
        session_fy_id=ctx.financial_year.id if ctx.financial_year else None,
        doc_date=payload.document_date,
    )
    if payload.document_date < fy.start_date or payload.document_date > fy.end_date:
        raise AppError(
            code="DOCUMENT_DATE_OUT_OF_PERIOD",
            message=f"Document date {payload.document_date} falls outside {fy.label}.",
            status_code=422,
        )

    line_inputs = list(payload.lines)
    addl_mfg_cost = _q4(payload.additional_manufacturing_cost)

    if payload.document_type == "MANUFACTURING_JOURNAL" and payload.bom_id is not None and len(line_inputs) == 0:
        bom = _load_bom(db, company_id=company.id, bom_id=payload.bom_id)
        batches = payload.production_batches or Decimal("1.0000")
        src_default = payload.source_godown_id or bom.default_godown_id
        dest_default = payload.destination_godown_id or bom.default_godown_id
        for comp in bom.components:
            eff_qty = _q4(
                comp.quantity_per_batch * batches * (Decimal("1") + comp.scrap_percent / Decimal("100"))
            )
            line_inputs.append(
                InventoryDocumentLineInput(
                    line_role="CONSUMPTION",
                    item_id=comp.component_item_id,
                    source_godown_id=comp.default_godown_id or src_default,
                    txn_quantity=eff_qty,
                    txn_unit_id=comp.unit_id,
                    unit_cost=Decimal("0.0000"),
                )
            )
        line_inputs.append(
            InventoryDocumentLineInput(
                line_role="PRODUCTION",
                item_id=bom.finished_item_id,
                destination_godown_id=dest_default,
                txn_quantity=_q4(bom.output_quantity * batches),
                txn_unit_id=bom.output_unit_id,
                unit_cost=Decimal("0.0000"),
            )
        )
        if addl_mfg_cost == Decimal("0.0000") and bom.additional_cost_per_batch > 0:
            addl_mfg_cost = _q4(bom.additional_cost_per_batch * batches)

    doc_lines: list[InventoryDocumentLine] = []
    for idx, l_in in enumerate(line_inputs, start=1):
        item = db.scalar(
            select(StockItem).where(StockItem.id == l_in.item_id, StockItem.company_id == company.id, StockItem.is_active.is_(True))
        )
        if item is None:
            raise AppError(code="STOCK_ITEM_NOT_FOUND", message=f"Line {idx}: stock item not found or inactive.", status_code=404)
        if item.item_type == "SERVICE":
            raise AppError(code="SERVICE_ITEM_NO_STOCK", message=f"Line {idx}: SERVICE item '{item.sku}' cannot have inventory movements.", status_code=422)

        unit_id = l_in.txn_unit_id or item.base_unit_id
        uom = db.scalar(select(UnitOfMeasure).where(UnitOfMeasure.id == unit_id, UnitOfMeasure.company_id == company.id))
        if uom is None:
            raise AppError(code="UOM_NOT_FOUND", message=f"Line {idx}: unit not found.", status_code=404)
        factor = _resolve_conversion_factor(db, company_id=company.id, item=item, from_unit_id=unit_id)

        role = l_in.line_role
        if payload.document_type in ("OPENING_STOCK", "STOCK_RECEIPT"):
            role = "IN"
        elif payload.document_type == "STOCK_ISSUE":
            role = "OUT"
        elif payload.document_type == "STOCK_TRANSFER":
            role = "TRANSFER"
        elif payload.document_type == "PHYSICAL_VERIFICATION":
            role = "PHYSICAL_COUNT"

        src_gd = l_in.source_godown_id
        dest_gd = l_in.destination_godown_id

        for gd_id in [g for g in (src_gd, dest_gd) if g is not None]:
            gd = db.scalar(select(Godown).where(Godown.id == gd_id, Godown.company_id == company.id, Godown.is_active.is_(True)))
            if gd is None:
                raise AppError(code="GODOWN_NOT_FOUND", message=f"Line {idx}: godown not found or inactive.", status_code=404)

        if role == "TRANSFER":
            if not src_gd or not dest_gd or src_gd == dest_gd:
                raise AppError(
                    code="INVALID_TRANSFER_GODOWNS",
                    message=f"Line {idx}: transfer requires distinct source and destination godowns.",
                    status_code=422,
                )
        elif role in ("IN", "PRODUCTION") and dest_gd is None:
            raise AppError(code="GODOWN_REQUIRED", message=f"Line {idx}: destination godown is required.", status_code=422)
        elif role in ("OUT", "CONSUMPTION") and src_gd is None:
            raise AppError(code="GODOWN_REQUIRED", message=f"Line {idx}: source godown is required.", status_code=422)
        elif role == "PHYSICAL_COUNT":
            if src_gd is None and dest_gd is None:
                raise AppError(code="GODOWN_REQUIRED", message=f"Line {idx}: godown is required for physical count.", status_code=422)
            src_gd = src_gd or dest_gd
            if l_in.physical_counted_qty is None:
                raise AppError(code="PHYSICAL_COUNT_REQUIRED", message=f"Line {idx}: physical_counted_qty is required.", status_code=422)

        _validate_company_ledger(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            ledger_id=l_in.contra_ledger_id,
            field_name=f"line {idx} contra_ledger_id",
        )

        txn_qty = _q4(l_in.physical_counted_qty if role == "PHYSICAL_COUNT" else l_in.txn_quantity)
        if role != "PHYSICAL_COUNT" and txn_qty <= 0:
            raise AppError(code="QUANTITY_POSITIVE", message=f"Line {idx}: quantity must be positive.", status_code=422)

        base_qty = _q4(txn_qty * factor)
        total_cost = _q4(txn_qty * l_in.unit_cost)

        doc_lines.append(
            InventoryDocumentLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                line_number=idx,
                line_role=role,
                item_id=item.id,
                source_godown_id=src_gd,
                destination_godown_id=dest_gd,
                batch_number=(l_in.batch_number.strip() if l_in.batch_number else None),
                mfg_date=l_in.mfg_date,
                expiry_date=l_in.expiry_date,
                serial_numbers_json=json.dumps([s.strip() for s in l_in.serial_numbers if s.strip()]) if l_in.serial_numbers else None,
                txn_quantity=txn_qty,
                txn_unit_id=unit_id,
                conversion_factor=factor,
                base_quantity=base_qty,
                unit_cost=_q4(l_in.unit_cost),
                total_cost=total_cost,
                physical_counted_qty=_q4(l_in.physical_counted_qty) if l_in.physical_counted_qty is not None else None,
                adjustment_reason=l_in.adjustment_reason,
                contra_ledger_id=l_in.contra_ledger_id,
            )
        )

    doc = InventoryDocument(
        organization_id=ctx.organization.id,
        company_id=company.id,
        financial_year_id=fy.id,
        branch_id=payload.branch_id,
        document_type=payload.document_type,
        status="DRAFT",
        document_date=payload.document_date,
        reference_number=payload.reference_number,
        bom_id=payload.bom_id,
        production_batches=_q4(payload.production_batches) if payload.production_batches is not None else None,
        additional_manufacturing_cost=addl_mfg_cost,
        idempotency_key=idempotency_key,
        notes=payload.notes,
        created_by_user_id=ctx.user.id,
        lines=doc_lines,
    )
    db.add(doc)
    db.commit()
    return _load_document(db, organization_id=ctx.organization.id, company_id=company.id, document_id=doc.id)


def _get_item_asset_ledger_id(item: StockItem, settings: InventoryCompanySettings) -> uuid.UUID:
    lid = item.inventory_asset_ledger_id or settings.default_inventory_asset_ledger_id
    if lid is None:
        raise AppError(
            code="INVENTORY_LEDGER_NOT_CONFIGURED",
            message=f"Configure Inventory Asset Ledger in Inventory Settings or on item '{item.sku}'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return lid


def _get_item_cogs_ledger_id(item: StockItem, settings: InventoryCompanySettings) -> uuid.UUID | None:
    return item.cogs_ledger_id or settings.default_cogs_ledger_id


def post_inventory_document(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    document_id: uuid.UUID,
    request_id: str | None,
    ip_address: str | None,
) -> InventoryDocument:
    """Atomically post InventoryDocument: create StockMovements, update FIFO/Avg layers, and post perpetual GL Voucher."""
    try:
        doc = _load_document(
            db, organization_id=ctx.organization.id, company_id=company.id, document_id=document_id
        )
        if doc.status != "DRAFT":
            raise AppError(
                code="DOCUMENT_ALREADY_POSTED",
                message=f"Document is already {doc.status}.",
                status_code=status.HTTP_409_CONFLICT,
            )

        fy = db.get(FinancialYear, doc.financial_year_id)
        assert fy is not None
        if fy.status != "OPEN":
            raise AppError(
                code="FINANCIAL_PERIOD_LOCKED",
                message=f"Financial year '{fy.label}' is {fy.status}.",
                status_code=status.HTTP_409_CONFLICT,
            )

        settings = get_or_init_inventory_settings(
            db, organization_id=ctx.organization.id, company=company
        )
        doc_number = _allocate_inv_doc_number(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            fy=fy,
            document_type=doc.document_type,
        )

        gl_debits: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
        gl_credits: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
        total_in = Decimal("0.0000")
        total_out = Decimal("0.0000")

        # Separate non-production lines first so MANUFACTURING_JOURNAL / STOCK_JOURNAL consumption absorbs cost into production
        first_pass = [l for l in doc.lines if l.line_role != "PRODUCTION"]
        prod_lines = [l for l in doc.lines if l.line_role == "PRODUCTION"]
        consumed_cost_pool = Decimal("0.0000")

        for line in first_pass:
            item = line.item
            serials = _parse_serials(line.serial_numbers_json)

            if line.line_role == "IN":
                batch = _resolve_or_create_batch(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    item=item,
                    batch_number=line.batch_number,
                    mfg_date=line.mfg_date,
                    expiry_date=line.expiry_date,
                    is_inbound=True,
                )
                assert line.destination_godown_id is not None
                mov_type = "OPENING_STOCK" if doc.document_type == "OPENING_STOCK" else (
                    "ADJUSTMENT_IN" if doc.document_type == "STOCK_ADJUSTMENT" else "STOCK_RECEIPT"
                )
                mov = _apply_inbound_movement(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=fy.id,
                    settings=settings,
                    source_type="INVENTORY_DOCUMENT",
                    source_id=doc.id,
                    source_number=doc_number,
                    source_line_id=line.id,
                    movement_date=doc.document_date,
                    movement_type=mov_type,
                    item=item,
                    godown_id=line.destination_godown_id,
                    batch=batch,
                    serial_numbers=serials,
                    txn_quantity=line.txn_quantity,
                    txn_unit_id=line.txn_unit_id,
                    conversion_factor=line.conversion_factor,
                    base_quantity=line.base_quantity,
                    total_cost=line.total_cost,
                )
                line.batch_id = batch.id if batch else None
                total_in = _q4(total_in + mov.total_cost)

                if settings.inventory_gl_mode == "PERPETUAL" and mov.total_cost > 0:
                    contra = (
                        line.contra_ledger_id
                        or (
                            settings.default_opening_stock_equity_ledger_id
                            if doc.document_type == "OPENING_STOCK"
                            else settings.default_stock_adjustment_ledger_id
                        )
                    )
                    if contra is not None:
                        asset_lid = _get_item_asset_ledger_id(item, settings)
                        gl_debits[asset_lid] += mov.total_cost
                        gl_credits[contra] += mov.total_cost

            elif line.line_role in ("OUT", "CONSUMPTION"):
                batch = _resolve_or_create_batch(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    item=item,
                    batch_number=line.batch_number,
                    mfg_date=None,
                    expiry_date=None,
                    is_inbound=False,
                )
                assert line.source_godown_id is not None
                mov_type = (
                    "MANUFACTURING_CONSUMPTION"
                    if doc.document_type == "MANUFACTURING_JOURNAL" or line.line_role == "CONSUMPTION"
                    else ("ADJUSTMENT_OUT" if doc.document_type == "STOCK_ADJUSTMENT" else "STOCK_ISSUE")
                )
                mov = _apply_outbound_movement(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=fy.id,
                    settings=settings,
                    source_type="INVENTORY_DOCUMENT",
                    source_id=doc.id,
                    source_number=doc_number,
                    source_line_id=line.id,
                    movement_date=doc.document_date,
                    movement_type=mov_type,
                    item=item,
                    godown_id=line.source_godown_id,
                    batch=batch,
                    serial_numbers=serials,
                    txn_quantity=line.txn_quantity,
                    txn_unit_id=line.txn_unit_id,
                    conversion_factor=line.conversion_factor,
                    base_quantity=line.base_quantity,
                    serial_target_status="CONSUMED" if line.line_role == "CONSUMPTION" else "ISSUED",
                )
                line.batch_id = batch.id if batch else None
                line.unit_cost = mov.unit_cost
                line.total_cost = mov.total_cost
                total_out = _q4(total_out + mov.total_cost)
                if line.line_role == "CONSUMPTION":
                    consumed_cost_pool = _q4(consumed_cost_pool + mov.total_cost)
                elif settings.inventory_gl_mode == "PERPETUAL" and mov.total_cost > 0:
                    contra = (
                        line.contra_ledger_id
                        or (
                            settings.default_stock_adjustment_ledger_id
                            if doc.document_type == "STOCK_ADJUSTMENT"
                            else _get_item_cogs_ledger_id(item, settings)
                        )
                    )
                    if contra is not None:
                        asset_lid = _get_item_asset_ledger_id(item, settings)
                        gl_debits[contra] += mov.total_cost
                        gl_credits[asset_lid] += mov.total_cost
                elif doc.document_type == "MANUFACTURING_JOURNAL" and line.line_role == "CONSUMPTION":
                    pass

                if doc.document_type == "STOCK_JOURNAL" and line.line_role == "CONSUMPTION" and not prod_lines and settings.inventory_gl_mode == "PERPETUAL" and mov.total_cost > 0:
                    contra = line.contra_ledger_id or _get_item_cogs_ledger_id(item, settings)
                    if contra is not None:
                        asset_lid = _get_item_asset_ledger_id(item, settings)
                        gl_debits[contra] += mov.total_cost
                        gl_credits[asset_lid] += mov.total_cost

            elif line.line_role == "TRANSFER":
                batch = _resolve_or_create_batch(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    item=item,
                    batch_number=line.batch_number,
                    mfg_date=None,
                    expiry_date=None,
                    is_inbound=False,
                )
                assert line.source_godown_id is not None and line.destination_godown_id is not None
                out_mov = _apply_outbound_movement(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=fy.id,
                    settings=settings,
                    source_type="INVENTORY_DOCUMENT",
                    source_id=doc.id,
                    source_number=doc_number,
                    source_line_id=line.id,
                    movement_date=doc.document_date,
                    movement_type="TRANSFER_OUT",
                    item=item,
                    godown_id=line.source_godown_id,
                    batch=batch,
                    serial_numbers=serials,
                    txn_quantity=line.txn_quantity,
                    txn_unit_id=line.txn_unit_id,
                    conversion_factor=line.conversion_factor,
                    base_quantity=line.base_quantity,
                    transfer_to_godown_id=line.destination_godown_id,
                )
                # Serial numbers already transferred to destination_godown_id cleanly in outbound step; avoid duplicate serial insert
                in_mov = _apply_inbound_movement(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=fy.id,
                    settings=settings,
                    source_type="INVENTORY_DOCUMENT",
                    source_id=doc.id,
                    source_number=doc_number,
                    source_line_id=line.id,
                    movement_date=doc.document_date,
                    movement_type="TRANSFER_IN",
                    item=item,
                    godown_id=line.destination_godown_id,
                    batch=batch,
                    serial_numbers=[] if item.track_serials else serials,
                    txn_quantity=line.txn_quantity,
                    txn_unit_id=line.txn_unit_id,
                    conversion_factor=line.conversion_factor,
                    base_quantity=line.base_quantity,
                    total_cost=out_mov.total_cost,
                )
                if item.track_serials and serials:
                    in_mov.serial_numbers_json = json.dumps(serials)
                line.batch_id = batch.id if batch else None
                line.unit_cost = out_mov.unit_cost
                line.total_cost = out_mov.total_cost
                total_out = _q4(total_out + out_mov.total_cost)
                total_in = _q4(total_in + in_mov.total_cost)

            elif line.line_role == "PHYSICAL_COUNT":
                batch = _resolve_or_create_batch(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    item=item,
                    batch_number=line.batch_number,
                    mfg_date=line.mfg_date,
                    expiry_date=line.expiry_date,
                    is_inbound=True,
                )
                gd_id = line.source_godown_id or line.destination_godown_id
                assert gd_id is not None
                bal = _lock_balance(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    item_id=item.id,
                    godown_id=gd_id,
                    batch_id=batch.id if batch else None,
                )
                book_qty = bal.qty_on_hand
                counted_base = line.base_quantity
                variance = _q4(counted_base - book_qty)
                line.batch_id = batch.id if batch else None
                line.book_qty_snapshot = book_qty
                line.variance_qty = variance

                if variance > 0:
                    gain_unit_cost = (
                        line.unit_cost
                        if line.unit_cost > 0
                        else (bal.avg_unit_cost if bal.avg_unit_cost > 0 else item.standard_cost)
                    )
                    gain_cost = _q4(variance * gain_unit_cost)
                    mov = _apply_inbound_movement(
                        db,
                        organization_id=ctx.organization.id,
                        company_id=company.id,
                        financial_year_id=fy.id,
                        settings=settings,
                        source_type="INVENTORY_DOCUMENT",
                        source_id=doc.id,
                        source_number=doc_number,
                        source_line_id=line.id,
                        movement_date=doc.document_date,
                        movement_type="PHYSICAL_GAIN",
                        item=item,
                        godown_id=gd_id,
                        batch=batch,
                        serial_numbers=serials,
                        txn_quantity=_q4(variance / line.conversion_factor),
                        txn_unit_id=line.txn_unit_id,
                        conversion_factor=line.conversion_factor,
                        base_quantity=variance,
                        total_cost=gain_cost,
                    )
                    line.unit_cost = mov.unit_cost
                    line.total_cost = mov.total_cost
                    total_in = _q4(total_in + mov.total_cost)
                    if settings.inventory_gl_mode == "PERPETUAL" and mov.total_cost > 0:
                        adj_lid = line.contra_ledger_id or settings.default_stock_adjustment_ledger_id
                        if adj_lid is not None:
                            asset_lid = _get_item_asset_ledger_id(item, settings)
                            gl_debits[asset_lid] += mov.total_cost
                            gl_credits[adj_lid] += mov.total_cost
                elif variance < 0:
                    loss_qty = abs(variance)
                    mov = _apply_outbound_movement(
                        db,
                        organization_id=ctx.organization.id,
                        company_id=company.id,
                        financial_year_id=fy.id,
                        settings=settings,
                        source_type="INVENTORY_DOCUMENT",
                        source_id=doc.id,
                        source_number=doc_number,
                        source_line_id=line.id,
                        movement_date=doc.document_date,
                        movement_type="PHYSICAL_LOSS",
                        item=item,
                        godown_id=gd_id,
                        batch=batch,
                        serial_numbers=serials,
                        txn_quantity=_q4(loss_qty / line.conversion_factor),
                        txn_unit_id=line.txn_unit_id,
                        conversion_factor=line.conversion_factor,
                        base_quantity=loss_qty,
                        serial_target_status="SCRAPPED",
                    )
                    line.unit_cost = mov.unit_cost
                    line.total_cost = mov.total_cost
                    total_out = _q4(total_out + mov.total_cost)
                    if settings.inventory_gl_mode == "PERPETUAL" and mov.total_cost > 0:
                        adj_lid = line.contra_ledger_id or settings.default_stock_adjustment_ledger_id
                        if adj_lid is not None:
                            asset_lid = _get_item_asset_ledger_id(item, settings)
                            gl_debits[adj_lid] += mov.total_cost
                            gl_credits[asset_lid] += mov.total_cost

        # Second pass: PRODUCTION lines (BOM Manufacturing or Stock Journal Output)
        if prod_lines:
            total_prod_pool = _q4(consumed_cost_pool + doc.additional_manufacturing_cost)
            total_prod_base_qty = sum((p.base_quantity for p in prod_lines), Decimal("0.0000"))

            for p_idx, line in enumerate(prod_lines):
                item = line.item
                serials = _parse_serials(line.serial_numbers_json)
                batch = _resolve_or_create_batch(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    item=item,
                    batch_number=line.batch_number,
                    mfg_date=line.mfg_date,
                    expiry_date=line.expiry_date,
                    is_inbound=True,
                )
                assert line.destination_godown_id is not None

                if line.total_cost > 0 and consumed_cost_pool == Decimal("0"):
                    line_prod_cost = line.total_cost
                elif len(prod_lines) == 1:
                    line_prod_cost = total_prod_pool
                elif total_prod_base_qty > 0:
                    if p_idx == len(prod_lines) - 1:
                        allocated_so_far = sum((p.total_cost for p in prod_lines[:-1]), Decimal("0.0000"))
                        line_prod_cost = _q4(total_prod_pool - allocated_so_far)
                    else:
                        line_prod_cost = _q4(total_prod_pool * line.base_quantity / total_prod_base_qty)
                else:
                    line_prod_cost = Decimal("0.0000")

                mov = _apply_inbound_movement(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=fy.id,
                    settings=settings,
                    source_type="INVENTORY_DOCUMENT",
                    source_id=doc.id,
                    source_number=doc_number,
                    source_line_id=line.id,
                    movement_date=doc.document_date,
                    movement_type="MANUFACTURING_PRODUCTION",
                    item=item,
                    godown_id=line.destination_godown_id,
                    batch=batch,
                    serial_numbers=serials,
                    txn_quantity=line.txn_quantity,
                    txn_unit_id=line.txn_unit_id,
                    conversion_factor=line.conversion_factor,
                    base_quantity=line.base_quantity,
                    total_cost=line_prod_cost,
                )
                line.batch_id = batch.id if batch else None
                line.unit_cost = mov.unit_cost
                line.total_cost = mov.total_cost
                total_in = _q4(total_in + mov.total_cost)

            if settings.inventory_gl_mode == "PERPETUAL":
                # Balance GL asset transformation: Cr consumed items, Cr WIP/overhead, Dr produced items
                for c_line in [l for l in first_pass if l.line_role == "CONSUMPTION"]:
                    if c_line.total_cost > 0:
                        gl_credits[_get_item_asset_ledger_id(c_line.item, settings)] += c_line.total_cost
                for p_line in prod_lines:
                    if p_line.total_cost > 0:
                        gl_debits[_get_item_asset_ledger_id(p_line.item, settings)] += p_line.total_cost
                if doc.additional_manufacturing_cost > 0:
                    wip_lid = settings.default_manufacturing_wip_ledger_id or settings.default_stock_adjustment_ledger_id
                    if wip_lid is None:
                        raise AppError(
                            code="MANUFACTURING_LEDGER_REQUIRED",
                            message="Configure Manufacturing WIP or Stock Adjustment Ledger for additional manufacturing cost.",
                            status_code=422,
                        )
                    gl_credits[wip_lid] += doc.additional_manufacturing_cost

        # Create atomic GL Voucher if debits/credits were accumulated (skip net-zero same-ledger self-transfers)
        voucher_id: uuid.UUID | None = None
        net_by_ledger: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
        for lid, amt in gl_debits.items():
            net_by_ledger[lid] += amt
        for lid, amt in gl_credits.items():
            net_by_ledger[lid] -= amt

        voucher_lines = [
            VoucherLineInput(
                ledger_id=lid,
                debit_amount=amt if amt > 0 else Decimal("0"),
                credit_amount=-amt if amt < 0 else Decimal("0"),
            )
            for lid, amt in net_by_ledger.items()
            if amt != Decimal("0.0000")
        ]
        if len(voucher_lines) >= 2:
            draft_v = create_draft_voucher(
                db,
                ctx=ctx,
                company=company,
                payload=VoucherCreateRequest(
                    financial_year_id=fy.id,
                    branch_id=doc.branch_id,
                    voucher_type="JOURNAL",
                    voucher_date=doc.document_date,
                    posting_date=doc.document_date,
                    currency_code=company.base_currency,
                    exchange_rate=Decimal("1.000000"),
                    reference_number=doc_number,
                    reference_date=doc.document_date,
                    narration=f"Inventory {doc.document_type} {doc_number}",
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
                idempotency_key=f"inv-doc-{doc.id}",
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
            voucher_id = posted_v.id

        if voucher_id is not None:
            for m in db.scalars(
                select(StockMovement).where(
                    StockMovement.company_id == company.id,
                    StockMovement.source_type == "INVENTORY_DOCUMENT",
                    StockMovement.source_id == doc.id,
                )
            ).all():
                m.voucher_id = voucher_id

        doc.document_number = doc_number
        doc.status = "POSTED"
        doc.voucher_id = voucher_id
        doc.total_in_value = total_in
        doc.total_out_value = total_out
        doc.posted_at = utcnow()
        doc.posted_by_user_id = ctx.user.id

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="inventory.document.posted",
            entity_type="inventory_document",
            entity_id=str(doc.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={
                "document_type": doc.document_type,
                "document_number": doc_number,
                "total_in_value": str(total_in),
                "total_out_value": str(total_out),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _load_document(db, organization_id=ctx.organization.id, company_id=company.id, document_id=document_id)


def reverse_inventory_document(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    document_id: uuid.UUID,
    reason: str,
    request_id: str | None,
    ip_address: str | None,
) -> InventoryDocument:
    """Reverse a posted inventory document by posting mirror stock movements and reversing its GL voucher atomically."""
    try:
        original = _load_document(
            db, organization_id=ctx.organization.id, company_id=company.id, document_id=document_id
        )
        if original.status != "POSTED":
            raise AppError(
                code="INVENTORY_DOCUMENT_NOT_REVERSIBLE",
                message=f"Only POSTED documents can be reversed (current status: {original.status}).",
                status_code=status.HTTP_409_CONFLICT,
            )

        fy = db.get(FinancialYear, original.financial_year_id)
        assert fy is not None
        if fy.status != "OPEN":
            raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"Financial year '{fy.label}' is {fy.status}.", status_code=409)

        settings = get_or_init_inventory_settings(db, organization_id=ctx.organization.id, company=company)
        orig_movements = list(
            db.scalars(
                select(StockMovement)
                .options(joinedload(StockMovement.item), joinedload(StockMovement.batch))
                .where(
                    StockMovement.company_id == company.id,
                    StockMovement.source_type == "INVENTORY_DOCUMENT",
                    StockMovement.source_id == original.id,
                )
                .order_by(asc(StockMovement.direction), desc(StockMovement.created_at), desc(StockMovement.id))
            ).all()
        )
        rev_number = _allocate_inv_doc_number(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            fy=fy,
            document_type="STOCK_JOURNAL",
        )

        rev_doc = InventoryDocument(
            organization_id=ctx.organization.id,
            company_id=company.id,
            financial_year_id=fy.id,
            branch_id=original.branch_id,
            document_type="STOCK_JOURNAL",
            document_number=rev_number,
            status="POSTED",
            document_date=original.document_date,
            reference_number=original.document_number,
            reversed_document_id=original.id,
            notes=f"Reversal of {original.document_number}: {reason}",
            created_by_user_id=ctx.user.id,
            posted_at=utcnow(),
            posted_by_user_id=ctx.user.id,
        )
        db.add(rev_doc)
        db.flush()

        for mov in orig_movements:
            serials = _parse_serials(mov.serial_numbers_json)
            if mov.direction == "IN":
                _apply_outbound_movement(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=fy.id,
                    settings=settings,
                    source_type="INVENTORY_DOCUMENT",
                    source_id=rev_doc.id,
                    source_number=rev_number,
                    source_line_id=None,
                    movement_date=original.document_date,
                    movement_type="REVERSAL_OUT",
                    item=mov.item,
                    godown_id=mov.godown_id,
                    batch=mov.batch,
                    serial_numbers=serials,
                    txn_quantity=mov.txn_quantity,
                    txn_unit_id=mov.txn_unit_id,
                    conversion_factor=mov.conversion_factor,
                    base_quantity=mov.base_quantity,
                )
            else:
                _apply_inbound_movement(
                    db,
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=fy.id,
                    settings=settings,
                    source_type="INVENTORY_DOCUMENT",
                    source_id=rev_doc.id,
                    source_number=rev_number,
                    source_line_id=None,
                    movement_date=original.document_date,
                    movement_type="REVERSAL_IN",
                    item=mov.item,
                    godown_id=mov.godown_id,
                    batch=mov.batch,
                    serial_numbers=serials,
                    txn_quantity=mov.txn_quantity,
                    txn_unit_id=mov.txn_unit_id,
                    conversion_factor=mov.conversion_factor,
                    base_quantity=mov.base_quantity,
                    total_cost=mov.total_cost,
                    allow_reactivate_serials=True,
                )

        if original.voucher_id is not None:
            rev_voucher = reverse_voucher(
                db,
                ctx=ctx,
                company=company,
                voucher_id=original.voucher_id,
                reason=f"Inventory reversal {original.document_number}: {reason}",
                reversal_date=original.document_date,
                idempotency_key=f"inv-rev-{original.id}",
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
            rev_doc.voucher_id = rev_voucher.id

        original.status = "REVERSED"
        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="inventory.document.reversed",
            entity_type="inventory_document",
            entity_id=str(original.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"reversal_document_number": rev_number, "reason": reason},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _load_document(db, organization_id=ctx.organization.id, company_id=company.id, document_id=rev_doc.id)


def apply_gst_invoice_inventory_movements(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    invoice: GstInvoice,
    doc_number: str,
) -> list[VoucherLineInput]:
    """Executed inside GST invoice posting transaction to apply stock receipts/issues and return extra COGS/Asset GL lines."""
    stock_lines = [l for l in invoice.lines if l.stock_item_id is not None]
    if not stock_lines:
        return []

    settings = get_or_init_gst_inv_settings(db, organization_id=ctx.organization.id, company=company)
    extra_gl: list[VoucherLineInput] = []
    itc_eligible = invoice.itc_eligibility == "ELIGIBLE"

    for line in stock_lines:
        item = db.scalar(
            select(StockItem).where(StockItem.id == line.stock_item_id, StockItem.company_id == company.id)
        )
        if item is None:
            raise AppError(code="STOCK_ITEM_NOT_FOUND", message="Referenced stock item not found.", status_code=404)
        if item.item_type == "SERVICE":
            continue

        godown_id = line.godown_id
        if godown_id is None:
            default_gd = db.scalar(
                select(Godown).where(
                    Godown.company_id == company.id, Godown.is_default.is_(True), Godown.is_active.is_(True)
                )
            )
            if default_gd is None:
                raise AppError(
                    code="GODOWN_REQUIRED",
                    message=f"Specify godown or set a default godown for stock item '{item.sku}'.",
                    status_code=422,
                )
            godown_id = default_gd.id

        unit_id = line.txn_unit_id or item.base_unit_id
        factor = _resolve_conversion_factor(db, company_id=company.id, item=item, from_unit_id=unit_id)
        base_qty = _q4(line.quantity * factor)
        serials = _parse_serials(line.serial_numbers_json)
        batch = db.get(StockBatch, line.batch_id) if line.batch_id else None
        if item.track_batches and batch is None:
            raise AppError(code="BATCH_NUMBER_REQUIRED", message=f"Batch required for item '{item.sku}'.", status_code=422)

        line_tax = line.cgst_amount + line.sgst_amount + line.igst_amount + line.cess_amount
        line_cost_value = _q4(line.taxable_value + (Decimal("0.0000") if itc_eligible else line_tax))
        asset_lid = _get_item_asset_ledger_id(item, settings) if settings.inventory_gl_mode == "PERPETUAL" else None

        if invoice.document_type == "PURCHASE_BILL":
            _apply_inbound_movement(
                db,
                organization_id=ctx.organization.id,
                company_id=company.id,
                financial_year_id=invoice.financial_year_id,
                settings=settings,
                source_type="GST_INVOICE",
                source_id=invoice.id,
                source_number=doc_number,
                source_line_id=line.id,
                movement_date=invoice.document_date,
                movement_type="PURCHASE_RECEIPT",
                item=item,
                godown_id=godown_id,
                batch=batch,
                serial_numbers=serials,
                txn_quantity=line.quantity,
                txn_unit_id=unit_id,
                conversion_factor=factor,
                base_quantity=base_qty,
                total_cost=line_cost_value,
            )
            if settings.inventory_gl_mode == "PERPETUAL" and asset_lid is not None and line.account_ledger_id != asset_lid and line_cost_value > 0:
                extra_gl.append(VoucherLineInput(ledger_id=asset_lid, debit_amount=line_cost_value, credit_amount=Decimal("0")))
                extra_gl.append(VoucherLineInput(ledger_id=line.account_ledger_id, debit_amount=Decimal("0"), credit_amount=line_cost_value))

        elif invoice.document_type == "DEBIT_NOTE":
            mov = _apply_outbound_movement(
                db,
                organization_id=ctx.organization.id,
                company_id=company.id,
                financial_year_id=invoice.financial_year_id,
                settings=settings,
                source_type="GST_INVOICE",
                source_id=invoice.id,
                source_number=doc_number,
                source_line_id=line.id,
                movement_date=invoice.document_date,
                movement_type="PURCHASE_RETURN",
                item=item,
                godown_id=godown_id,
                batch=batch,
                serial_numbers=serials,
                txn_quantity=line.quantity,
                txn_unit_id=unit_id,
                conversion_factor=factor,
                base_quantity=base_qty,
            )
            if settings.inventory_gl_mode == "PERPETUAL" and asset_lid is not None:
                # Ensure Inventory Asset GL decreases by exact FIFO/Avg out cost (`mov.total_cost`), balancing variance vs COGS/Adjustment
                cogs_lid = _get_item_cogs_ledger_id(item, settings) or settings.default_stock_adjustment_ledger_id
                if line.account_ledger_id != asset_lid:
                    extra_gl.append(VoucherLineInput(ledger_id=line.account_ledger_id, debit_amount=line_cost_value, credit_amount=Decimal("0")))
                    extra_gl.append(VoucherLineInput(ledger_id=asset_lid, debit_amount=Decimal("0"), credit_amount=mov.total_cost))
                    diff = _q4(mov.total_cost - line_cost_value)
                    if diff != Decimal("0") and cogs_lid is not None:
                        extra_gl.append(
                            VoucherLineInput(
                                ledger_id=cogs_lid,
                                debit_amount=diff if diff > 0 else Decimal("0"),
                                credit_amount=-diff if diff < 0 else Decimal("0"),
                            )
                        )
                elif mov.total_cost != line_cost_value and cogs_lid is not None:
                    diff = _q4(mov.total_cost - line_cost_value)
                    extra_gl.append(
                        VoucherLineInput(
                            ledger_id=asset_lid,
                            debit_amount=-diff if diff < 0 else Decimal("0"),
                            credit_amount=diff if diff > 0 else Decimal("0"),
                        )
                    )
                    extra_gl.append(
                        VoucherLineInput(
                            ledger_id=cogs_lid,
                            debit_amount=diff if diff > 0 else Decimal("0"),
                            credit_amount=-diff if diff < 0 else Decimal("0"),
                        )
                    )

        elif invoice.document_type == "SALES_INVOICE":
            mov = _apply_outbound_movement(
                db,
                organization_id=ctx.organization.id,
                company_id=company.id,
                financial_year_id=invoice.financial_year_id,
                settings=settings,
                source_type="GST_INVOICE",
                source_id=invoice.id,
                source_number=doc_number,
                source_line_id=line.id,
                movement_date=invoice.document_date,
                movement_type="SALES_ISSUE",
                item=item,
                godown_id=godown_id,
                batch=batch,
                serial_numbers=serials,
                txn_quantity=line.quantity,
                txn_unit_id=unit_id,
                conversion_factor=factor,
                base_quantity=base_qty,
            )
            if settings.inventory_gl_mode == "PERPETUAL" and mov.total_cost > 0:
                assert asset_lid is not None
                cogs_lid = _get_item_cogs_ledger_id(item, settings)
                if cogs_lid is None:
                    raise AppError(
                        code="COGS_LEDGER_NOT_CONFIGURED",
                        message=f"Configure Default COGS Ledger in Inventory Settings or on item '{item.sku}' for perpetual sales costing.",
                        status_code=422,
                    )
                extra_gl.append(VoucherLineInput(ledger_id=cogs_lid, debit_amount=mov.total_cost, credit_amount=Decimal("0")))
                extra_gl.append(VoucherLineInput(ledger_id=asset_lid, debit_amount=Decimal("0"), credit_amount=mov.total_cost))

        elif invoice.document_type == "CREDIT_NOTE":
            # Sales return: value at original invoice issue cost if linked, else current avg / standard cost
            ret_unit_cost = item.standard_cost
            if invoice.original_invoice_id is not None:
                orig_mov = db.scalar(
                    select(StockMovement).where(
                        StockMovement.company_id == company.id,
                        StockMovement.source_type == "GST_INVOICE",
                        StockMovement.source_id == invoice.original_invoice_id,
                        StockMovement.item_id == item.id,
                        StockMovement.direction == "OUT",
                    )
                )
                if orig_mov is not None:
                    ret_unit_cost = orig_mov.unit_cost
            else:
                cur_bal = db.scalar(
                    select(StockBalance).where(
                        StockBalance.company_id == company.id,
                        StockBalance.item_id == item.id,
                        StockBalance.godown_id == godown_id,
                    )
                )
                if cur_bal is not None and cur_bal.avg_unit_cost > 0:
                    ret_unit_cost = cur_bal.avg_unit_cost

            ret_total_cost = _q4(base_qty * ret_unit_cost)
            mov = _apply_inbound_movement(
                db,
                organization_id=ctx.organization.id,
                company_id=company.id,
                financial_year_id=invoice.financial_year_id,
                settings=settings,
                source_type="GST_INVOICE",
                source_id=invoice.id,
                source_number=doc_number,
                source_line_id=line.id,
                movement_date=invoice.document_date,
                movement_type="SALES_RETURN",
                item=item,
                godown_id=godown_id,
                batch=batch,
                serial_numbers=serials,
                txn_quantity=line.quantity,
                txn_unit_id=unit_id,
                conversion_factor=factor,
                base_quantity=base_qty,
                total_cost=ret_total_cost,
                allow_reactivate_serials=True,
            )
            if settings.inventory_gl_mode == "PERPETUAL" and mov.total_cost > 0:
                assert asset_lid is not None
                cogs_lid = _get_item_cogs_ledger_id(item, settings)
                if cogs_lid is None:
                    raise AppError(
                        code="COGS_LEDGER_NOT_CONFIGURED",
                        message="Configure Default COGS Ledger in Inventory Settings for perpetual sales return.",
                        status_code=422,
                    )
                extra_gl.append(VoucherLineInput(ledger_id=asset_lid, debit_amount=mov.total_cost, credit_amount=Decimal("0")))
                extra_gl.append(VoucherLineInput(ledger_id=cogs_lid, debit_amount=Decimal("0"), credit_amount=mov.total_cost))

    return extra_gl


def get_or_init_gst_inv_settings(
    db: Session, *, organization_id: uuid.UUID, company: Company
) -> InventoryCompanySettings:
    return get_or_init_inventory_settings(db, organization_id=organization_id, company=company)


def get_stock_summary(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    godown_id: uuid.UUID | None = None,
    below_reorder_only: bool = False,
) -> list[StockBalanceSummaryRow]:
    stmt = (
        select(StockBalance, StockItem, UnitOfMeasure, Godown, StockBatch)
        .join(StockItem, StockBalance.item_id == StockItem.id)
        .join(UnitOfMeasure, StockItem.base_unit_id == UnitOfMeasure.id)
        .join(Godown, StockBalance.godown_id == Godown.id)
        .outerjoin(StockBatch, StockBalance.batch_id == StockBatch.id)
        .where(
            StockBalance.organization_id == ctx.organization.id,
            StockBalance.company_id == company.id,
        )
        .order_by(asc(StockItem.sku), asc(Godown.code))
    )
    if godown_id is not None:
        stmt = stmt.where(StockBalance.godown_id == godown_id)

    rows = db.execute(stmt).all()
    item_totals: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    for bal, item, *_ in rows:
        item_totals[item.id] += bal.qty_on_hand

    result: list[StockBalanceSummaryRow] = []
    for bal, item, uom, gd, batch in rows:
        below_reorder = item.reorder_level > 0 and item_totals[item.id] <= item.reorder_level
        if below_reorder_only and not below_reorder:
            continue
        result.append(
            StockBalanceSummaryRow(
                item_id=item.id,
                sku=item.sku,
                item_name=item.name,
                base_unit_symbol=uom.symbol,
                valuation_method=item.valuation_method,  # type: ignore[arg-type]
                godown_id=gd.id,
                godown_code=gd.code,
                godown_name=gd.name,
                batch_id=batch.id if batch else None,
                batch_number=batch.batch_number if batch else None,
                expiry_date=batch.expiry_date if batch else None,
                qty_on_hand=str(bal.qty_on_hand),
                avg_unit_cost=str(bal.avg_unit_cost),
                stock_value=str(bal.stock_value),
                reorder_level=str(item.reorder_level),
                below_reorder=below_reorder,
            )
        )
    return result


def get_inventory_ageing(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    as_of_date: date,
) -> list[InventoryAgeingRow]:
    layers = db.execute(
        select(InventoryCostLayer, StockItem, UnitOfMeasure, Godown)
        .join(StockItem, InventoryCostLayer.item_id == StockItem.id)
        .join(UnitOfMeasure, StockItem.base_unit_id == UnitOfMeasure.id)
        .join(Godown, InventoryCostLayer.godown_id == Godown.id)
        .where(
            InventoryCostLayer.organization_id == ctx.organization.id,
            InventoryCostLayer.company_id == company.id,
            InventoryCostLayer.remaining_qty > 0,
            InventoryCostLayer.receipt_date <= as_of_date,
        )
        .order_by(asc(StockItem.sku), asc(Godown.code))
    ).all()

    grouped: dict[tuple[uuid.UUID, uuid.UUID], dict] = {}
    for layer, item, uom, gd in layers:
        key = (item.id, gd.id)
        if key not in grouped:
            grouped[key] = {
                "item_id": item.id,
                "sku": item.sku,
                "item_name": item.name,
                "godown_name": gd.name,
                "base_unit_symbol": uom.symbol,
                "qty_0_30": Decimal("0.0000"),
                "val_0_30": Decimal("0.0000"),
                "qty_31_60": Decimal("0.0000"),
                "val_31_60": Decimal("0.0000"),
                "qty_61_90": Decimal("0.0000"),
                "val_61_90": Decimal("0.0000"),
                "qty_90_plus": Decimal("0.0000"),
                "val_90_plus": Decimal("0.0000"),
            }
        age_days = (as_of_date - layer.receipt_date).days
        if age_days <= 30:
            bucket = "0_30"
        elif age_days <= 60:
            bucket = "31_60"
        elif age_days <= 90:
            bucket = "61_90"
        else:
            bucket = "90_plus"
        grouped[key][f"qty_{bucket}"] += layer.remaining_qty
        grouped[key][f"val_{bucket}"] += layer.remaining_value

    rows: list[InventoryAgeingRow] = []
    for entry in grouped.values():
        tot_q = entry["qty_0_30"] + entry["qty_31_60"] + entry["qty_61_90"] + entry["qty_90_plus"]
        tot_v = entry["val_0_30"] + entry["val_31_60"] + entry["val_61_90"] + entry["val_90_plus"]
        rows.append(
            InventoryAgeingRow(
                item_id=entry["item_id"],
                sku=entry["sku"],
                item_name=entry["item_name"],
                godown_name=entry["godown_name"],
                base_unit_symbol=entry["base_unit_symbol"],
                qty_0_30=str(entry["qty_0_30"]),
                val_0_30=str(entry["val_0_30"]),
                qty_31_60=str(entry["qty_31_60"]),
                val_31_60=str(entry["val_31_60"]),
                qty_61_90=str(entry["qty_61_90"]),
                val_61_90=str(entry["val_61_90"]),
                qty_90_plus=str(entry["qty_90_plus"]),
                val_90_plus=str(entry["val_90_plus"]),
                total_qty=str(tot_q),
                total_value=str(tot_v),
            )
        )
    return rows


def get_inventory_gl_reconciliation(
    db: Session, *, ctx: TenantContext, company: Company
) -> InventoryGlReconciliationResponse:
    """Compare total stock subledger value against configured Inventory Asset GL ledger balances."""
    settings = get_or_init_inventory_settings(db, organization_id=ctx.organization.id, company=company)
    subledger_val = _q4(
        Decimal(
            str(
                db.scalar(
                    select(func.coalesce(func.sum(StockBalance.stock_value), 0)).where(
                        StockBalance.organization_id == ctx.organization.id,
                        StockBalance.company_id == company.id,
                    )
                )
                or 0
            )
        )
    )

    asset_lids: set[uuid.UUID] = set()
    if settings.default_inventory_asset_ledger_id is not None:
        asset_lids.add(settings.default_inventory_asset_ledger_id)
    for lid in db.scalars(
        select(StockItem.inventory_asset_ledger_id).where(
            StockItem.company_id == company.id, StockItem.inventory_asset_ledger_id.is_not(None)
        )
    ).all():
        if lid is not None:
            asset_lids.add(lid)

    gl_bal = Decimal("0.0000")
    if asset_lids:
        row = db.execute(
            select(
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            ).where(
                JournalEntry.company_id == company.id,
                JournalEntry.ledger_id.in_(list(asset_lids)),
            )
        ).one()
        gl_bal = _q4(Decimal(str(row[0])) - Decimal(str(row[1])))

    diff = _q4(abs(subledger_val - gl_bal))
    return InventoryGlReconciliationResponse(
        company_id=company.id,
        gl_mode=settings.inventory_gl_mode,  # type: ignore[arg-type]
        stock_subledger_value=str(subledger_val),
        inventory_asset_gl_balance=str(gl_bal),
        difference=str(diff),
        reconciled=(diff == Decimal("0.0000")),
        tracked_asset_ledger_ids=sorted(asset_lids, key=str),
    )
