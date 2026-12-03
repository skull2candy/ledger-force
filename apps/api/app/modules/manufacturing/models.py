"""Normalized PostgreSQL models for Manufacturing Execution, Production Orders, WIP, Scrap & Job Costing."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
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

from app.core.database import Base, MoneyNumeric, TimestampMixin, UUIDPrimaryKeyMixin, zero_money


class ManufacturingSettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-company Manufacturing WIP, Scrap, Wastage, Labour & Overhead GL ledger defaults."""

    __tablename__ = "manufacturing_settings"
    __table_args__ = (UniqueConstraint("company_id", name="uq_mfg_settings_company"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    default_wip_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_labour_absorbed_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_overhead_absorbed_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_scrap_recovery_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_wastage_loss_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_variance_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_raw_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )
    default_fg_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )
    default_scrap_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )


class ProductionOrder(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Shop-floor Production / Work Order tracking BOM, WIP, Scrap, Wastage & Job Costing."""

    __tablename__ = "production_orders"
    __table_args__ = (
        UniqueConstraint("company_id", "order_number", name="uq_prod_order_company_num"),
        CheckConstraint("planned_quantity > 0", name="prod_order_planned_qty_positive"),
        CheckConstraint("produced_quantity >= 0", name="prod_order_produced_non_neg"),
        CheckConstraint("scrap_quantity >= 0", name="prod_order_scrap_non_neg"),
        CheckConstraint("wastage_quantity >= 0", name="prod_order_wastage_non_neg"),
        CheckConstraint(
            "status IN ('DRAFT', 'RELEASED', 'IN_PROGRESS', 'COMPLETED', 'CLOSED', 'CANCELLED')",
            name="prod_order_valid_status",
        ),
        Index("ix_prod_orders_company_status", "company_id", "status"),
        Index("ix_prod_orders_company_cc", "company_id", "cost_centre_id"),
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
    cost_centre_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="SET NULL"), nullable=True
    )
    order_number: Mapped[str] = mapped_column(String(48), nullable=False)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    target_completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    bom_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bills_of_materials.id", ondelete="SET NULL"), nullable=True
    )
    finished_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="RESTRICT"), nullable=False
    )
    output_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    source_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )
    finished_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )
    scrap_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )
    wip_ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )

    planned_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    produced_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    scrap_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    wastage_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="RELEASED")

    total_material_issued_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_labour_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_overhead_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_scrap_credit: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_wastage_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_finished_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_variance_closed: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    unit_finished_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    wip_balance: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    close_voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    components: Mapped[list["ProductionOrderComponent"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="ProductionOrderComponent.line_number"
    )
    material_issues: Mapped[list["ProductionMaterialIssue"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="ProductionMaterialIssue.issue_date"
    )
    cost_entries: Mapped[list["ProductionCostEntry"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="ProductionCostEntry.cost_date"
    )
    completions: Mapped[list["ProductionCompletion"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="ProductionCompletion.completion_date"
    )


class ProductionOrderComponent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Planned raw material requirement & issued tracking per Production Order."""

    __tablename__ = "production_order_components"
    __table_args__ = (
        UniqueConstraint("production_order_id", "line_number", name="uq_prod_order_comp_line"),
        CheckConstraint("planned_qty > 0", name="prod_comp_planned_positive"),
        CheckConstraint("issued_qty >= 0", name="prod_comp_issued_non_neg"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    production_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("production_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    component_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="RESTRICT"), nullable=False
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    planned_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    scrap_allowance_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=zero_money, nullable=False)
    issued_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    issued_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    default_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )

    order: Mapped[ProductionOrder] = relationship(back_populates="components")


class ProductionMaterialIssue(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Material issue event transferring raw materials from warehouse to Manufacturing WIP."""

    __tablename__ = "production_material_issues"
    __table_args__ = (UniqueConstraint("company_id", "issue_number", name="uq_prod_mat_issue_num"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    production_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("production_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    issue_number: Mapped[str] = mapped_column(String(48), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    issued_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    order: Mapped[ProductionOrder] = relationship(back_populates="material_issues")
    lines: Mapped[list["ProductionMaterialIssueLine"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan", order_by="ProductionMaterialIssueLine.id"
    )


class ProductionMaterialIssueLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Issued component line tied to an immutable StockMovement."""

    __tablename__ = "production_material_issue_lines"
    __table_args__ = (CheckConstraint("txn_quantity > 0", name="prod_mat_issue_qty_positive"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    issue_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("production_material_issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="RESTRICT"), nullable=False
    )
    godown_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="RESTRICT"), nullable=False
    )
    batch_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    txn_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    txn_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    base_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    stock_movement_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_movements.id", ondelete="SET NULL"), nullable=True
    )

    issue: Mapped[ProductionMaterialIssue] = relationship(back_populates="lines")


class ProductionCostEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Traceable direct labour, machine hour, subcontracting, or overhead absorption into WIP."""

    __tablename__ = "production_cost_entries"
    __table_args__ = (
        CheckConstraint(
            "cost_type IN ('DIRECT_LABOUR', 'FACTORY_OVERHEAD', 'MACHINE_HOURS', 'SUBCONTRACTING')",
            name="prod_cost_valid_type",
        ),
        CheckConstraint("amount > 0", name="prod_cost_amt_positive"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    production_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("production_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cost_date: Mapped[date] = mapped_column(Date, nullable=False)
    cost_type: Mapped[str] = mapped_column(String(24), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    hours_or_units: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), default=zero_money, nullable=False)
    rate_per_unit: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    offset_ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    order: Mapped[ProductionOrder] = relationship(back_populates="cost_entries")


class ProductionCompletion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Finished goods output, recoverable scrap receipt & wastage write-off from Production Order WIP."""

    __tablename__ = "production_completions"
    __table_args__ = (
        UniqueConstraint("company_id", "completion_number", name="uq_prod_comp_num"),
        CheckConstraint("finished_qty > 0", name="prod_comp_fg_positive"),
        CheckConstraint("scrap_qty >= 0 AND wastage_qty >= 0", name="prod_comp_scrap_wastage_non_neg"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    production_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("production_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    completion_number: Mapped[str] = mapped_column(String(48), nullable=False)
    completion_date: Mapped[date] = mapped_column(Date, nullable=False)
    finished_godown_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="RESTRICT"), nullable=False
    )
    batch_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    finished_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    finished_unit_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    finished_total_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    scrap_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="SET NULL"), nullable=True
    )
    scrap_godown_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True
    )
    scrap_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    scrap_value: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    wastage_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), default=zero_money, nullable=False)
    wastage_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    wastage_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)

    fg_movement_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_movements.id", ondelete="SET NULL"), nullable=True
    )
    scrap_movement_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_movements.id", ondelete="SET NULL"), nullable=True
    )
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    posted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    order: Mapped[ProductionOrder] = relationship(back_populates="completions")
