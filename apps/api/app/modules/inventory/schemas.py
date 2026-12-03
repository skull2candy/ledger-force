"""Pydantic v2 schemas for Inventory Management, Valuation, BOM Manufacturing, and Reports."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

ValuationMethod = Literal["FIFO", "WEIGHTED_AVG"]
NegativeStockPolicy = Literal["BLOCK", "WARN", "ALLOW"]
ItemNegativeStockPolicy = Literal["INHERIT", "BLOCK", "WARN", "ALLOW"]
InventoryGlMode = Literal["PERPETUAL", "PERIODIC"]
StockItemType = Literal["GOODS", "RAW_MATERIAL", "FINISHED_GOOD", "CONSUMABLE", "SERVICE"]
InventoryDocumentType = Literal[
    "OPENING_STOCK",
    "STOCK_RECEIPT",
    "STOCK_ISSUE",
    "STOCK_TRANSFER",
    "STOCK_ADJUSTMENT",
    "PHYSICAL_VERIFICATION",
    "STOCK_JOURNAL",
    "MANUFACTURING_JOURNAL",
]
InventoryLineRole = Literal["IN", "OUT", "TRANSFER", "PHYSICAL_COUNT", "CONSUMPTION", "PRODUCTION"]


class InventorySettingsUpsertRequest(BaseModel):
    """Configure company valuation method, negative stock policy, and perpetual GL ledgers."""

    default_valuation_method: ValuationMethod = "FIFO"
    negative_stock_policy: NegativeStockPolicy = "BLOCK"
    inventory_gl_mode: InventoryGlMode = "PERPETUAL"
    default_inventory_asset_ledger_id: uuid.UUID | None = None
    default_cogs_ledger_id: uuid.UUID | None = None
    default_stock_adjustment_ledger_id: uuid.UUID | None = None
    default_manufacturing_wip_ledger_id: uuid.UUID | None = None
    default_opening_stock_equity_ledger_id: uuid.UUID | None = None


class InventorySettingsResponse(BaseModel):
    """Company inventory settings."""

    id: uuid.UUID
    company_id: uuid.UUID
    default_valuation_method: ValuationMethod
    negative_stock_policy: NegativeStockPolicy
    inventory_gl_mode: InventoryGlMode
    default_inventory_asset_ledger_id: uuid.UUID | None
    default_cogs_ledger_id: uuid.UUID | None
    default_stock_adjustment_ledger_id: uuid.UUID | None
    default_manufacturing_wip_ledger_id: uuid.UUID | None
    default_opening_stock_equity_ledger_id: uuid.UUID | None


class StockGroupCreateRequest(BaseModel):
    """Create hierarchical stock group."""

    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    parent_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=255)

    @field_validator("code")
    @classmethod
    def upper_code(cls, v: str) -> str:
        return v.strip().upper()


class StockGroupResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    parent_id: uuid.UUID | None
    code: str
    name: str
    description: str | None
    is_active: bool


class StockCategoryCreateRequest(BaseModel):
    """Create stock category."""

    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("code")
    @classmethod
    def upper_code(cls, v: str) -> str:
        return v.strip().upper()


class StockCategoryResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    code: str
    name: str
    description: str | None
    is_active: bool


class UnitCreateRequest(BaseModel):
    """Create Unit of Measure."""

    symbol: str = Field(min_length=1, max_length=16, pattern=r"^[A-Za-z0-9_/-]+$")
    formal_name: str = Field(min_length=2, max_length=80)
    uqc: str = Field(default="NOS", min_length=2, max_length=12)
    decimal_places: int = Field(default=2, ge=0, le=4)

    @field_validator("symbol", "uqc")
    @classmethod
    def upper_uom(cls, v: str) -> str:
        return v.strip().upper()


class UnitResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    symbol: str
    formal_name: str
    uqc: str
    decimal_places: int
    is_active: bool


class UnitConversionCreateRequest(BaseModel):
    """Create exact decimal conversion: 1 from_unit = factor * to_unit."""

    item_id: uuid.UUID | None = None
    from_unit_id: uuid.UUID
    to_unit_id: uuid.UUID
    factor: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=6)

    @model_validator(mode="after")
    def validate_units_distinct(self) -> "UnitConversionCreateRequest":
        if self.from_unit_id == self.to_unit_id:
            raise ValueError("from_unit_id and to_unit_id must be distinct.")
        return self


class UnitConversionResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    item_id: uuid.UUID | None
    from_unit_id: uuid.UUID
    from_unit_symbol: str
    to_unit_id: uuid.UUID
    to_unit_symbol: str
    factor: str
    is_active: bool


class GodownCreateRequest(BaseModel):
    """Create warehouse / godown."""

    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    branch_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    address: str | None = Field(default=None, max_length=300)
    state_code: str | None = Field(default=None, max_length=2)
    is_default: bool = False

    @field_validator("code")
    @classmethod
    def upper_code(cls, v: str) -> str:
        return v.strip().upper()


class GodownResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    branch_id: uuid.UUID | None
    parent_id: uuid.UUID | None
    code: str
    name: str
    address: str | None
    state_code: str | None
    is_default: bool
    is_active: bool


class StockItemCreateRequest(BaseModel):
    """Create SKU / Stock Item master."""

    sku: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    stock_group_id: uuid.UUID | None = None
    stock_category_id: uuid.UUID | None = None
    base_unit_id: uuid.UUID
    hsn_sac_id: uuid.UUID | None = None
    item_type: StockItemType = "GOODS"
    valuation_method: ValuationMethod = "FIFO"
    negative_stock_policy: ItemNegativeStockPolicy = "INHERIT"
    track_batches: bool = False
    track_expiry: bool = False
    track_serials: bool = False
    reorder_level: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    reorder_quantity: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    standard_cost: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    standard_selling_price: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    inventory_asset_ledger_id: uuid.UUID | None = None
    cogs_ledger_id: uuid.UUID | None = None

    @field_validator("sku")
    @classmethod
    def upper_sku(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def validate_tracking(self) -> "StockItemCreateRequest":
        if self.track_expiry and not self.track_batches:
            self.track_batches = True
        return self


class StockItemResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    sku: str
    name: str
    description: str | None
    stock_group_id: uuid.UUID | None
    stock_group_name: str | None
    stock_category_id: uuid.UUID | None
    stock_category_name: str | None
    base_unit_id: uuid.UUID
    base_unit_symbol: str
    hsn_sac_id: uuid.UUID | None
    item_type: StockItemType
    valuation_method: ValuationMethod
    negative_stock_policy: ItemNegativeStockPolicy
    track_batches: bool
    track_expiry: bool
    track_serials: bool
    reorder_level: str
    reorder_quantity: str
    standard_cost: str
    standard_selling_price: str
    inventory_asset_ledger_id: uuid.UUID | None
    cogs_ledger_id: uuid.UUID | None
    is_active: bool


class BomComponentInput(BaseModel):
    component_item_id: uuid.UUID
    quantity_per_batch: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=4)
    unit_id: uuid.UUID
    scrap_percent: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), lt=Decimal("100"))
    default_godown_id: uuid.UUID | None = None


class BomCreateRequest(BaseModel):
    """Create Bill of Materials recipe."""

    bom_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)
    version: int = Field(default=1, ge=1)
    finished_item_id: uuid.UUID
    output_quantity: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=4)
    output_unit_id: uuid.UUID
    default_godown_id: uuid.UUID | None = None
    additional_cost_per_batch: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    notes: str | None = None
    components: list[BomComponentInput] = Field(min_length=1)

    @field_validator("bom_code")
    @classmethod
    def upper_bom(cls, v: str) -> str:
        return v.strip().upper()


class BomComponentResponse(BaseModel):
    id: uuid.UUID
    line_number: int
    component_item_id: uuid.UUID
    component_sku: str
    component_name: str
    quantity_per_batch: str
    unit_id: uuid.UUID
    unit_symbol: str
    scrap_percent: str
    default_godown_id: uuid.UUID | None


class BomResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    bom_code: str
    name: str
    version: int
    finished_item_id: uuid.UUID
    finished_sku: str
    finished_name: str
    output_quantity: str
    output_unit_id: uuid.UUID
    output_unit_symbol: str
    default_godown_id: uuid.UUID | None
    additional_cost_per_batch: str
    notes: str | None
    is_active: bool
    components: list[BomComponentResponse]


class InventoryDocumentLineInput(BaseModel):
    """Line item for Inventory Document creation."""

    line_role: InventoryLineRole = "IN"
    item_id: uuid.UUID
    source_godown_id: uuid.UUID | None = None
    destination_godown_id: uuid.UUID | None = None
    batch_number: str | None = Field(default=None, max_length=64)
    mfg_date: date | None = None
    expiry_date: date | None = None
    serial_numbers: list[str] = Field(default_factory=list)
    txn_quantity: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), max_digits=18, decimal_places=4)
    txn_unit_id: uuid.UUID | None = None
    unit_cost: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"), max_digits=18, decimal_places=4)
    physical_counted_qty: Decimal | None = Field(default=None, ge=Decimal("0"), max_digits=18, decimal_places=4)
    adjustment_reason: str | None = Field(default=None, max_length=200)
    contra_ledger_id: uuid.UUID | None = None


class InventoryDocumentCreateRequest(BaseModel):
    """Create draft Inventory Document (or BOM-driven Manufacturing Journal)."""

    financial_year_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    document_type: InventoryDocumentType
    document_date: date
    reference_number: str | None = Field(default=None, max_length=64)
    bom_id: uuid.UUID | None = None
    production_batches: Decimal | None = Field(default=None, gt=Decimal("0"), max_digits=18, decimal_places=4)
    additional_manufacturing_cost: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    destination_godown_id: uuid.UUID | None = None
    source_godown_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)
    lines: list[InventoryDocumentLineInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_lines_or_bom(self) -> "InventoryDocumentCreateRequest":
        if self.document_type == "MANUFACTURING_JOURNAL":
            if self.bom_id is None and len(self.lines) == 0:
                raise ValueError("MANUFACTURING_JOURNAL requires either bom_id with production_batches or explicit lines.")
            if self.bom_id is not None and self.production_batches is None:
                self.production_batches = Decimal("1.0000")
        elif len(self.lines) == 0:
            raise ValueError("At least one inventory line item is required.")
        return self


class InventoryDocumentLineResponse(BaseModel):
    id: uuid.UUID
    line_number: int
    line_role: InventoryLineRole
    item_id: uuid.UUID
    item_sku: str
    item_name: str
    source_godown_id: uuid.UUID | None
    destination_godown_id: uuid.UUID | None
    batch_id: uuid.UUID | None
    batch_number: str | None
    mfg_date: date | None
    expiry_date: date | None
    serial_numbers: list[str]
    txn_quantity: str
    txn_unit_id: uuid.UUID
    txn_unit_symbol: str
    conversion_factor: str
    base_quantity: str
    unit_cost: str
    total_cost: str
    physical_counted_qty: str | None
    book_qty_snapshot: str | None
    variance_qty: str | None
    adjustment_reason: str | None


class InventoryDocumentResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    branch_id: uuid.UUID | None
    document_type: InventoryDocumentType
    document_number: str | None
    status: str
    document_date: date
    reference_number: str | None
    bom_id: uuid.UUID | None
    production_batches: str | None
    additional_manufacturing_cost: str
    voucher_id: uuid.UUID | None
    reversed_document_id: uuid.UUID | None
    notes: str | None
    total_in_value: str
    total_out_value: str
    lines: list[InventoryDocumentLineResponse]
    created_at: datetime


class StockBalanceSummaryRow(BaseModel):
    item_id: uuid.UUID
    sku: str
    item_name: str
    base_unit_symbol: str
    valuation_method: ValuationMethod
    godown_id: uuid.UUID
    godown_code: str
    godown_name: str
    batch_id: uuid.UUID | None
    batch_number: str | None
    expiry_date: date | None
    qty_on_hand: str
    avg_unit_cost: str
    stock_value: str
    reorder_level: str
    below_reorder: bool


class StockMovementRow(BaseModel):
    id: uuid.UUID
    movement_date: date
    source_type: str
    source_id: uuid.UUID
    source_number: str
    movement_type: str
    direction: str
    item_id: uuid.UUID
    sku: str
    item_name: str
    godown_id: uuid.UUID
    godown_name: str
    batch_number: str | None
    serial_numbers: list[str]
    txn_quantity: str
    txn_unit_symbol: str
    conversion_factor: str
    base_quantity: str
    unit_cost: str
    total_cost: str
    running_qty_after: str
    running_value_after: str
    warning_flags: str | None
    voucher_id: uuid.UUID | None


class InventoryAgeingRow(BaseModel):
    item_id: uuid.UUID
    sku: str
    item_name: str
    godown_name: str
    base_unit_symbol: str
    qty_0_30: str
    val_0_30: str
    qty_31_60: str
    val_31_60: str
    qty_61_90: str
    val_61_90: str
    qty_90_plus: str
    val_90_plus: str
    total_qty: str
    total_value: str


class StockSerialRow(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    sku: str
    item_name: str
    serial_number: str
    batch_number: str | None
    godown_id: uuid.UUID | None
    godown_name: str | None
    status: str
    unit_cost: str


class InventoryGlReconciliationResponse(BaseModel):
    company_id: uuid.UUID
    gl_mode: InventoryGlMode
    stock_subledger_value: str
    inventory_asset_gl_balance: str
    difference: str
    reconciled: bool
    tracked_asset_ledger_ids: list[uuid.UUID]
