"""Normalized PostgreSQL models for Inventory Management, Stock Ledger, Valuation & BOM."""

import uuid
from datetime import date, datetime
from decimal import Decimal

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

from app.core.database import (
    Base,
    MoneyNumeric,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    zero_money,
)


class InventoryCompanySettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-company inventory valuation policy, negative stock control, and GL integration ledgers."""

    __tablename__ = "inventory_company_settings"
    __table_args__ = (
        UniqueConstraint("company_id", name="uq_inv_settings_company"),
        CheckConstraint(
            "default_valuation_method IN ('FIFO', 'WEIGHTED_AVG')",
            name="inv_settings_valid_valuation",
        ),
        CheckConstraint(
            "negative_stock_policy IN ('BLOCK', 'WARN', 'ALLOW')",
            name="inv_settings_valid_neg_policy",
        ),
        CheckConstraint(
            "inventory_gl_mode IN ('PERPETUAL', 'PERIODIC')",
            name="inv_settings_valid_gl_mode",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    default_valuation_method: Mapped[str] = mapped_column(String(20), nullable=False, default="FIFO")
    negative_stock_policy: Mapped[str] = mapped_column(String(12), nullable=False, default="BLOCK")
    inventory_gl_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="PERPETUAL")

    default_inventory_asset_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_cogs_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_stock_adjustment_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_manufacturing_wip_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_opening_stock_equity_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )


class StockGroup(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Hierarchical stock groups (e.g., Raw Materials, Finished Goods, Trading)."""

    __tablename__ = "stock_groups"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_stock_group_company_code"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_groups.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class StockCategory(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Orthogonal stock categorization (e.g., Grade, Brand, Finish, Packaging)."""

    __tablename__ = "stock_categories"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_stock_category_company_code"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class UnitOfMeasure(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stock unit of measure with UQC mapping and decimal scale."""

    __tablename__ = "units_of_measure"
    __table_args__ = (
        UniqueConstraint("company_id", "symbol", name="uq_uom_company_symbol"),
        CheckConstraint("decimal_places >= 0 AND decimal_places <= 4", name="uom_decimal_places_range"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    formal_name: Mapped[str] = mapped_column(String(80), nullable=False)
    uqc: Mapped[str] = mapped_column(String(12), nullable=False, default="NOS")
    decimal_places: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class UnitConversion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Exact Decimal conversion: 1 from_unit = factor * to_unit (optionally item-specific)."""

    __tablename__ = "unit_conversions"
    __table_args__ = (
        UniqueConstraint("company_id", "item_id", "from_unit_id", "to_unit_id", name="uq_uom_conversion_tuple"),
        CheckConstraint("factor > 0", name="uom_conv_positive_factor"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="CASCADE"), nullable=True
    )
    from_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="CASCADE"), nullable=False
    )
    to_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="CASCADE"), nullable=False
    )
    factor: Mapped[Decimal] = mapped_column(Numeric(18, 6, asdecimal=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    from_unit: Mapped[UnitOfMeasure] = relationship(foreign_keys=[from_unit_id])
    to_unit: Mapped[UnitOfMeasure] = relationship(foreign_keys=[to_unit_id])


class Godown(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Warehouse / Godown storage location, optionally scoped to a company Branch."""

    __tablename__ = "godowns"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_godown_company_code"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    state_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class StockItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """SKU / Stock Item master with valuation method, tracking flags, reorder thresholds & GL overrides."""

    __tablename__ = "stock_items"
    __table_args__ = (
        UniqueConstraint("company_id", "sku", name="uq_stock_item_company_sku"),
        CheckConstraint(
            "item_type IN ('GOODS', 'RAW_MATERIAL', 'FINISHED_GOOD', 'CONSUMABLE', 'SERVICE')",
            name="stock_item_valid_type",
        ),
        CheckConstraint(
            "valuation_method IN ('FIFO', 'WEIGHTED_AVG')",
            name="stock_item_valid_valuation",
        ),
        CheckConstraint(
            "negative_stock_policy IN ('INHERIT', 'BLOCK', 'WARN', 'ALLOW')",
            name="stock_item_valid_neg_policy",
        ),
        CheckConstraint("reorder_level >= 0 AND reorder_quantity >= 0", name="stock_item_reorder_non_neg"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    stock_group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_groups.id", ondelete="SET NULL"), nullable=True
    )
    stock_category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_categories.id", ondelete="SET NULL"), nullable=True
    )
    base_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    hsn_sac_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hsn_sac_codes.id", ondelete="SET NULL"), nullable=True
    )

    item_type: Mapped[str] = mapped_column(String(20), nullable=False, default="GOODS")
    valuation_method: Mapped[str] = mapped_column(String(20), nullable=False, default="FIFO")
    negative_stock_policy: Mapped[str] = mapped_column(String(12), nullable=False, default="INHERIT")

    track_batches: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    track_expiry: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    track_serials: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    reorder_level: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    reorder_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    standard_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    standard_selling_price: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    inventory_asset_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    cogs_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    stock_group: Mapped[StockGroup | None] = relationship()
    stock_category: Mapped[StockCategory | None] = relationship()
    base_unit: Mapped[UnitOfMeasure] = relationship()


class StockBatch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Lot / Batch metadata and expiry date per item."""

    __tablename__ = "stock_batches"
    __table_args__ = (
        UniqueConstraint("company_id", "item_id", "batch_number", name="uq_stock_batch_company_item_num"),
        Index("ix_stock_batch_expiry", "company_id", "expiry_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_number: Mapped[str] = mapped_column(String(64), nullable=False)
    mfg_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class StockSerialNumber(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Individual serial-number lifecycle tracking across godowns and statuses."""

    __tablename__ = "stock_serials"
    __table_args__ = (
        UniqueConstraint("company_id", "item_id", "serial_number", name="uq_stock_serial_company_item_num"),
        CheckConstraint(
            "status IN ('IN_STOCK', 'ISSUED', 'CONSUMED', 'SCRAPPED')",
            name="stock_serial_valid_status",
        ),
        Index("ix_stock_serial_lookup", "company_id", "item_id", "current_godown_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_batches.id", ondelete="SET NULL"), nullable=True
    )
    serial_number: Mapped[str] = mapped_column(String(96), nullable=False)
    current_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="IN_STOCK")
    unit_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    acquired_movement_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    last_movement_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class StockBalance(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Row-locked inventory balance bucket per (company, item, godown, batch_key)."""

    __tablename__ = "stock_balances"
    __table_args__ = (
        UniqueConstraint("company_id", "item_id", "godown_id", "batch_key", name="uq_stock_balance_bucket"),
        Index("ix_stock_balance_lookup", "company_id", "item_id", "godown_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="CASCADE"), nullable=False
    )
    godown_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_batches.id", ondelete="CASCADE"), nullable=True
    )
    batch_key: Mapped[str] = mapped_column(String(40), nullable=False, default="")

    qty_on_hand: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    avg_unit_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    stock_value: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)


class InventoryDocumentSequence(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-company, per-FY transaction-safe sequence for Inventory documents."""

    __tablename__ = "inventory_document_sequences"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "financial_year_id",
            "document_type",
            name="uq_inv_seq_company_fy_type",
        ),
        CheckConstraint("next_number >= 1", name="inv_seq_next_positive"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    financial_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("financial_years.id", ondelete="CASCADE"), nullable=False
    )
    document_type: Mapped[str] = mapped_column(String(32), nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    next_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    padding: Mapped[int] = mapped_column(Integer, default=5, nullable=False)


class BillOfMaterial(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Bill of Materials recipe defining raw material consumption for a finished good."""

    __tablename__ = "bills_of_materials"
    __table_args__ = (
        UniqueConstraint("company_id", "bom_code", "version", name="uq_bom_company_code_version"),
        CheckConstraint("output_quantity > 0", name="bom_output_qty_positive"),
        CheckConstraint("additional_cost_per_batch >= 0", name="bom_addl_cost_non_neg"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bom_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    finished_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="RESTRICT"), nullable=False
    )
    output_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    output_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    default_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )
    additional_cost_per_batch: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    finished_item: Mapped[StockItem] = relationship(foreign_keys=[finished_item_id])
    output_unit: Mapped[UnitOfMeasure] = relationship(foreign_keys=[output_unit_id])
    components: Mapped[list["BomComponent"]] = relationship(
        back_populates="bom", cascade="all, delete-orphan", order_by="BomComponent.line_number"
    )


class BomComponent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Raw material / sub-assembly input required per BOM batch."""

    __tablename__ = "bom_components"
    __table_args__ = (
        UniqueConstraint("bom_id", "line_number", name="uq_bom_comp_line"),
        CheckConstraint("quantity_per_batch > 0", name="bom_comp_qty_positive"),
        CheckConstraint("scrap_percent >= 0 AND scrap_percent < 100", name="bom_comp_scrap_valid"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    bom_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bills_of_materials.id", ondelete="CASCADE"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    component_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_per_batch: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    scrap_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    default_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )

    bom: Mapped[BillOfMaterial] = relationship(back_populates="components")
    component_item: Mapped[StockItem] = relationship(foreign_keys=[component_item_id])
    unit: Mapped[UnitOfMeasure] = relationship(foreign_keys=[unit_id])


class InventoryDocument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Operational inventory document (Opening Stock, Receipt, Issue, Transfer, Adjustment, Physical Count, Stock/Mfg Journal)."""

    __tablename__ = "inventory_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('OPENING_STOCK', 'STOCK_RECEIPT', 'STOCK_ISSUE', 'STOCK_TRANSFER', "
            "'STOCK_ADJUSTMENT', 'PHYSICAL_VERIFICATION', 'STOCK_JOURNAL', 'MANUFACTURING_JOURNAL')",
            name="inv_doc_valid_type",
        ),
        CheckConstraint("status IN ('DRAFT', 'POSTED', 'REVERSED')", name="inv_doc_valid_status"),
        UniqueConstraint("company_id", "idempotency_key", name="uq_inv_doc_idempotency"),
        Index("ix_inv_doc_company_date", "company_id", "document_date"),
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
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    document_type: Mapped[str] = mapped_column(String(32), nullable=False)
    document_number: Mapped[str | None] = mapped_column(String(48), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    document_date: Mapped[date] = mapped_column(Date, nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bom_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bills_of_materials.id", ondelete="SET NULL"), nullable=True
    )
    production_batches: Mapped[Decimal | None] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=True)
    additional_manufacturing_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    reversed_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory_documents.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(96), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_in_value: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_out_value: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    posted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    lines: Mapped[list["InventoryDocumentLine"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="InventoryDocumentLine.line_number"
    )


class InventoryDocumentLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Line items within an inventory document (supporting IN/OUT, Transfer pairs, Physical count, and BOM Manufacturing)."""

    __tablename__ = "inventory_document_lines"
    __table_args__ = (
        UniqueConstraint("document_id", "line_number", name="uq_inv_doc_line_num"),
        CheckConstraint("line_role IN ('IN', 'OUT', 'TRANSFER', 'PHYSICAL_COUNT', 'CONSUMPTION', 'PRODUCTION')", name="inv_line_valid_role"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    line_role: Mapped[str] = mapped_column(String(20), nullable=False)

    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="RESTRICT"), nullable=False
    )
    source_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="RESTRICT"), nullable=True
    )
    destination_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="RESTRICT"), nullable=True
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_batches.id", ondelete="SET NULL"), nullable=True
    )
    batch_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mfg_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    serial_numbers_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    txn_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    txn_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    conversion_factor: Mapped[Decimal] = mapped_column(Numeric(18, 6, asdecimal=True), default=Decimal("1.000000"), nullable=False)
    base_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)

    unit_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    physical_counted_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=True)
    book_qty_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=True)
    variance_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=True)
    adjustment_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    contra_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )

    document: Mapped[InventoryDocument] = relationship(back_populates="lines")
    item: Mapped[StockItem] = relationship(foreign_keys=[item_id])
    txn_unit: Mapped[UnitOfMeasure] = relationship(foreign_keys=[txn_unit_id])


class StockMovement(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Append-only immutable Stock Movement Ledger with full source document traceability."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("direction IN ('IN', 'OUT')", name="stock_mov_valid_dir"),
        CheckConstraint("base_quantity > 0", name="stock_mov_base_qty_positive"),
        CheckConstraint("total_cost >= 0", name="stock_mov_total_cost_non_neg"),
        Index("ix_stock_mov_company_item_date", "company_id", "item_id", "movement_date"),
        Index("ix_stock_mov_source", "company_id", "source_type", "source_id"),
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
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)  # INVENTORY_DOCUMENT | GST_INVOICE
    source_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_number: Mapped[str] = mapped_column(String(64), nullable=False)
    source_line_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)

    movement_date: Mapped[date] = mapped_column(Date, nullable=False)
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str] = mapped_column(String(3), nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="RESTRICT"), nullable=False
    )
    godown_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_batches.id", ondelete="SET NULL"), nullable=True
    )
    serial_numbers_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    txn_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    txn_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    conversion_factor: Mapped[Decimal] = mapped_column(Numeric(18, 6, asdecimal=True), nullable=False)
    base_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)

    unit_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    running_qty_after: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    running_value_after: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    warning_flags: Mapped[str | None] = mapped_column(String(255), nullable=True)
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )

    item: Mapped[StockItem] = relationship(foreign_keys=[item_id])
    godown: Mapped[Godown] = relationship(foreign_keys=[godown_id])
    batch: Mapped[StockBatch | None] = relationship(foreign_keys=[batch_id])
    txn_unit: Mapped[UnitOfMeasure] = relationship(foreign_keys=[txn_unit_id])


class InventoryCostLayer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """FIFO & Inventory Ageing receipt cost layer."""

    __tablename__ = "inventory_cost_layers"
    __table_args__ = (
        CheckConstraint("original_qty > 0", name="inv_layer_orig_positive"),
        CheckConstraint("remaining_qty >= 0", name="inv_layer_rem_non_neg"),
        Index("ix_inv_layer_fifo_scan", "company_id", "item_id", "godown_id", "batch_key", "receipt_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="CASCADE"), nullable=False
    )
    godown_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_batches.id", ondelete="CASCADE"), nullable=True
    )
    batch_key: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    source_movement_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_movements.id", ondelete="CASCADE"), nullable=False
    )
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False)
    original_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    remaining_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    remaining_value: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)


class InventoryCostAllocation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Audit mapping linking outward StockMovement lines to consumed FIFO cost layers."""

    __tablename__ = "inventory_cost_allocations"
    __table_args__ = (
        CheckConstraint("allocated_qty > 0", name="inv_alloc_qty_positive"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    out_movement_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_movements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    layer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory_cost_layers.id", ondelete="CASCADE"), nullable=False
    )
    allocated_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    allocated_value: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
