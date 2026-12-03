"""Normalized PostgreSQL models for Cost Accounting, Allocations, Budgets & Project Profitability."""

from datetime import date, datetime
from decimal import Decimal
import uuid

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

from app.core.database import Base, MoneyNumeric, TimestampMixin, UUIDPrimaryKeyMixin, zero_money


class CostCentreProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Extended costing profile (department/project/job estimates & lifecycle) for masters.CostCentre."""

    __tablename__ = "cost_centre_profiles"
    __table_args__ = (
        UniqueConstraint("company_id", "cost_centre_id", name="uq_cc_profile_company_cc"),
        CheckConstraint(
            "centre_type IN ('DEPARTMENT', 'PROJECT', 'JOB', 'PRODUCT_LINE', 'BRANCH')",
            name="cc_profile_valid_type",
        ),
        CheckConstraint(
            "project_status IN ('PLANNED', 'ACTIVE', 'ON_HOLD', 'COMPLETED', 'CANCELLED')",
            name="cc_profile_valid_status",
        ),
        CheckConstraint("estimated_revenue >= 0", name="cc_profile_est_rev_non_neg"),
        CheckConstraint("estimated_cost >= 0", name="cc_profile_est_cost_non_neg"),
        Index("ix_cc_profiles_company_type", "company_id", "centre_type"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    cost_centre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="CASCADE"), nullable=False
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    centre_type: Mapped[str] = mapped_column(String(20), nullable=False, default="DEPARTMENT")
    project_status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    estimated_revenue: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    estimated_cost: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    manager_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class CostAllocationRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Configurable rule for allocating overhead or shared pool costs across Cost Centres."""

    __tablename__ = "cost_allocation_rules"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_cost_alloc_rule_company_code"),
        CheckConstraint(
            "allocation_basis IN ('PERCENTAGE', 'FIXED_WEIGHT')",
            name="cost_alloc_rule_valid_basis",
        ),
        Index("ix_cost_alloc_rules_company", "company_id", "is_active"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_cost_centre_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="SET NULL"), nullable=True
    )
    source_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=True
    )
    allocation_basis: Mapped[str] = mapped_column(String(20), nullable=False, default="PERCENTAGE")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    targets: Mapped[list["CostAllocationTarget"]] = relationship(
        back_populates="rule",
        cascade="all, delete-orphan",
        order_by="CostAllocationTarget.id",
    )


class CostAllocationTarget(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Target Cost Centre weight/percentage in an allocation rule."""

    __tablename__ = "cost_allocation_targets"
    __table_args__ = (
        UniqueConstraint("rule_id", "target_cost_centre_id", name="uq_cost_alloc_target_cc"),
        CheckConstraint("weight_or_percent > 0", name="cost_alloc_target_positive"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_allocation_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_cost_centre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="RESTRICT"), nullable=False
    )
    target_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    weight_or_percent: Mapped[Decimal] = mapped_column(Numeric(12, 4, asdecimal=True), nullable=False)

    rule: Mapped[CostAllocationRule] = relationship(back_populates="targets")


class CostAllocationBatch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Posted or reversed cost allocation execution with optional balanced GL reclassification voucher."""

    __tablename__ = "cost_allocation_batches"
    __table_args__ = (
        UniqueConstraint("company_id", "batch_number", name="uq_cost_alloc_batch_num"),
        CheckConstraint("total_pool_amount > 0", name="cost_alloc_batch_pool_positive"),
        CheckConstraint("status IN ('POSTED', 'REVERSED')", name="cost_alloc_batch_valid_status"),
        Index("ix_cost_alloc_batches_company_fy", "company_id", "financial_year_id"),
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
    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_allocation_rules.id", ondelete="RESTRICT"), nullable=False
    )
    batch_number: Mapped[str] = mapped_column(String(48), nullable=False)
    period_from: Mapped[date] = mapped_column(Date, nullable=False)
    period_to: Mapped[date] = mapped_column(Date, nullable=False)
    posting_date: Mapped[date] = mapped_column(Date, nullable=False)
    source_ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )
    source_cost_centre_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="SET NULL"), nullable=True
    )
    total_pool_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="POSTED")
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    reversal_voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    posted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    lines: Mapped[list["CostAllocationLine"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan", order_by="CostAllocationLine.id"
    )


class CostAllocationLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-target Cost Centre allocation result row."""

    __tablename__ = "cost_allocation_lines"
    __table_args__ = (CheckConstraint("allocated_amount > 0", name="cost_alloc_line_positive"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_allocation_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_cost_centre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="RESTRICT"), nullable=False
    )
    target_ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )
    share_percent: Mapped[Decimal] = mapped_column(Numeric(9, 4, asdecimal=True), nullable=False)
    allocated_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)

    batch: Mapped[CostAllocationBatch] = relationship(back_populates="lines")


class CostBudget(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Departmental / Project Budget header with controlled Draft -> Approved workflow."""

    __tablename__ = "cost_budgets"
    __table_args__ = (
        UniqueConstraint("company_id", "financial_year_id", "budget_code", "version", name="uq_cost_budget_code_ver"),
        CheckConstraint("status IN ('DRAFT', 'APPROVED', 'ARCHIVED')", name="cost_budget_valid_status"),
        CheckConstraint("total_budget_amount >= 0", name="cost_budget_total_non_neg"),
        Index("ix_cost_budgets_company_fy_cc", "company_id", "financial_year_id", "cost_centre_id"),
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
    cost_centre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_centres.id", ondelete="RESTRICT"), nullable=False
    )
    budget_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    total_budget_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lines: Mapped[list["CostBudgetLine"]] = relationship(
        back_populates="budget", cascade="all, delete-orphan", order_by="CostBudgetLine.id"
    )


class CostBudgetLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-ledger and optional period-month budget line item."""

    __tablename__ = "cost_budget_lines"
    __table_args__ = (
        UniqueConstraint("budget_id", "ledger_id", "period_month", name="uq_cost_budget_line_ledger_month"),
        CheckConstraint("budget_type IN ('EXPENSE', 'REVENUE', 'CAPITAL')", name="cost_budget_line_valid_type"),
        CheckConstraint("period_month >= 0 AND period_month <= 12", name="cost_budget_line_valid_month"),
        CheckConstraint("budgeted_amount >= 0", name="cost_budget_line_amt_non_neg"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    budget_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cost_budgets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )
    budget_type: Mapped[str] = mapped_column(String(16), nullable=False, default="EXPENSE")
    period_month: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # 0 = Annual
    budgeted_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(200), nullable=True)

    budget: Mapped[CostBudget] = relationship(back_populates="lines")
