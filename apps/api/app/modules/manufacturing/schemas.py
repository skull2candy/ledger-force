"""Pydantic schemas for Manufacturing Execution, Production Orders, WIP, Scrap, Wastage & Job Costing."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field

ProdOrderStatus = Literal["DRAFT", "RELEASED", "IN_PROGRESS", "COMPLETED", "CLOSED", "CANCELLED"]
ProdCostType = Literal["DIRECT_LABOUR", "FACTORY_OVERHEAD", "MACHINE_HOURS", "SUBCONTRACTING"]


class ManufacturingSettingsUpsertRequest(BaseModel):
    default_wip_ledger_id: uuid.UUID | None = None
    default_labour_absorbed_ledger_id: uuid.UUID | None = None
    default_overhead_absorbed_ledger_id: uuid.UUID | None = None
    default_scrap_recovery_ledger_id: uuid.UUID | None = None
    default_wastage_loss_ledger_id: uuid.UUID | None = None
    default_variance_ledger_id: uuid.UUID | None = None
    default_raw_godown_id: uuid.UUID | None = None
    default_fg_godown_id: uuid.UUID | None = None
    default_scrap_godown_id: uuid.UUID | None = None


class ManufacturingSettingsResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    default_wip_ledger_id: uuid.UUID | None
    default_labour_absorbed_ledger_id: uuid.UUID | None
    default_overhead_absorbed_ledger_id: uuid.UUID | None
    default_scrap_recovery_ledger_id: uuid.UUID | None
    default_wastage_loss_ledger_id: uuid.UUID | None
    default_variance_ledger_id: uuid.UUID | None
    default_raw_godown_id: uuid.UUID | None
    default_fg_godown_id: uuid.UUID | None
    default_scrap_godown_id: uuid.UUID | None


class ProductionOrderComponentInput(BaseModel):
    component_item_id: uuid.UUID
    unit_id: uuid.UUID
    planned_qty: Decimal = Field(gt=Decimal("0"))
    scrap_allowance_percent: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), lt=Decimal("100"))
    default_godown_id: uuid.UUID | None = None


class ProductionOrderCreateRequest(BaseModel):
    financial_year_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    cost_centre_id: uuid.UUID | None = None
    order_date: date
    target_completion_date: date | None = None
    bom_id: uuid.UUID | None = None
    finished_item_id: uuid.UUID | None = None
    output_unit_id: uuid.UUID | None = None
    planned_quantity: Decimal = Field(gt=Decimal("0"))
    source_godown_id: uuid.UUID | None = None
    finished_godown_id: uuid.UUID | None = None
    scrap_godown_id: uuid.UUID | None = None
    wip_ledger_id: uuid.UUID | None = None
    notes: str | None = None
    components: list[ProductionOrderComponentInput] = Field(default_factory=list)


class ProductionOrderComponentResponse(BaseModel):
    id: uuid.UUID
    line_number: int
    component_item_id: uuid.UUID
    component_sku: str
    component_name: str
    unit_id: uuid.UUID
    unit_code: str
    planned_qty: str
    scrap_allowance_percent: str
    issued_qty: str
    issued_cost: str
    default_godown_id: uuid.UUID | None


class ProductionMaterialIssueLineInput(BaseModel):
    item_id: uuid.UUID
    godown_id: uuid.UUID | None = None
    batch_number: str | None = Field(default=None, max_length=64)
    txn_unit_id: uuid.UUID | None = None
    txn_quantity: Decimal = Field(gt=Decimal("0"))


class ProductionMaterialIssueRequest(BaseModel):
    issue_date: date
    notes: str | None = None
    lines: list[ProductionMaterialIssueLineInput] = Field(min_length=1)


class ProductionMaterialIssueLineResponse(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    item_sku: str
    item_name: str
    godown_id: uuid.UUID
    batch_number: str | None
    txn_quantity: str
    base_quantity: str
    unit_cost: str
    total_cost: str
    stock_movement_id: uuid.UUID | None


class ProductionMaterialIssueResponse(BaseModel):
    id: uuid.UUID
    issue_number: str
    issue_date: date
    total_cost: str
    voucher_id: uuid.UUID | None
    notes: str | None
    lines: list[ProductionMaterialIssueLineResponse]


class ProductionCostEntryRequest(BaseModel):
    cost_date: date
    cost_type: ProdCostType
    description: str = Field(min_length=2, max_length=200)
    hours_or_units: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    rate_per_unit: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    offset_ledger_id: uuid.UUID | None = None


class ProductionCostEntryResponse(BaseModel):
    id: uuid.UUID
    cost_date: date
    cost_type: ProdCostType
    description: str
    hours_or_units: str
    rate_per_unit: str
    amount: str
    offset_ledger_id: uuid.UUID
    voucher_id: uuid.UUID | None


class ProductionCompletionRequest(BaseModel):
    completion_date: date
    finished_godown_id: uuid.UUID | None = None
    batch_number: str | None = Field(default=None, max_length=64)
    finished_qty: Decimal = Field(gt=Decimal("0"))
    finished_total_cost: Decimal | None = Field(default=None, ge=Decimal("0"))
    scrap_item_id: uuid.UUID | None = None
    scrap_godown_id: uuid.UUID | None = None
    scrap_qty: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    scrap_value: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    wastage_qty: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    wastage_cost: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    wastage_reason: str | None = Field(default=None, max_length=200)
    mark_completed: bool = True
    notes: str | None = None


class ProductionCompletionResponse(BaseModel):
    id: uuid.UUID
    completion_number: str
    completion_date: date
    finished_godown_id: uuid.UUID
    batch_number: str | None
    finished_qty: str
    finished_unit_cost: str
    finished_total_cost: str
    scrap_qty: str
    scrap_value: str
    wastage_qty: str
    wastage_cost: str
    wastage_reason: str | None
    fg_movement_id: uuid.UUID | None
    scrap_movement_id: uuid.UUID | None
    voucher_id: uuid.UUID | None


class ProductionOrderResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    branch_id: uuid.UUID | None
    cost_centre_id: uuid.UUID | None
    order_number: str
    order_date: date
    target_completion_date: date | None
    bom_id: uuid.UUID | None
    finished_item_id: uuid.UUID
    finished_item_sku: str
    finished_item_name: str
    output_unit_id: uuid.UUID
    output_unit_code: str
    source_godown_id: uuid.UUID | None
    finished_godown_id: uuid.UUID | None
    scrap_godown_id: uuid.UUID | None
    wip_ledger_id: uuid.UUID
    planned_quantity: str
    produced_quantity: str
    scrap_quantity: str
    wastage_quantity: str
    status: ProdOrderStatus
    total_material_issued_cost: str
    total_labour_cost: str
    total_overhead_cost: str
    total_scrap_credit: str
    total_wastage_cost: str
    total_finished_cost: str
    total_variance_closed: str
    unit_finished_cost: str
    wip_balance: str
    close_voucher_id: uuid.UUID | None
    notes: str | None
    components: list[ProductionOrderComponentResponse]
    material_issues: list[ProductionMaterialIssueResponse]
    cost_entries: list[ProductionCostEntryResponse]
    completions: list[ProductionCompletionResponse]


class WipJobCostingRow(BaseModel):
    order_id: uuid.UUID
    order_number: str
    order_date: date
    status: ProdOrderStatus
    finished_item_sku: str
    finished_item_name: str
    cost_centre_id: uuid.UUID | None
    cost_centre_code: str | None
    planned_quantity: str
    produced_quantity: str
    material_cost: str
    labour_cost: str
    overhead_cost: str
    scrap_credit: str
    wastage_cost: str
    finished_cost: str
    unit_finished_cost: str
    wip_balance: str
    planned_vs_issued_qty_variance: str


class WipJobCostingReportResponse(BaseModel):
    company_id: uuid.UUID
    currency_code: str
    orders: list[WipJobCostingRow]
    total_wip_subledger: str
    gl_wip_closing_balance: str
    gl_difference: str
    reconciled: bool
