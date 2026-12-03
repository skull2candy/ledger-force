"""Normalized PostgreSQL models for Accounting Masters."""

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

from app.core.database import Base, MoneyNumeric, TimestampMixin, UUIDPrimaryKeyMixin, zero_money


class AccountGroup(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Hierarchical Chart of Accounts group scoped strictly to a company."""

    __tablename__ = "account_groups"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_account_groups_company_code"),
        UniqueConstraint("company_id", "name", name="uq_account_groups_company_name"),
        CheckConstraint(
            "classification IN ('ASSET', 'LIABILITY', 'EQUITY', 'INCOME', 'EXPENSE')",
            name="account_group_valid_classification",
        ),
        CheckConstraint(
            "nature IN ('DEBIT', 'CREDIT')",
            name="account_group_valid_nature",
        ),
        CheckConstraint(
            "(classification IN ('ASSET', 'EXPENSE') AND nature = 'DEBIT') OR "
            "(classification IN ('LIABILITY', 'EQUITY', 'INCOME') AND nature = 'CREDIT')",
            name="account_group_classification_nature_match",
        ),
        Index("ix_account_groups_org_company", "organization_id", "company_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("account_groups.id", ondelete="RESTRICT"),
        nullable=True,
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    classification: Mapped[str] = mapped_column(String(16), nullable=False)
    nature: Mapped[str] = mapped_column(String(8), nullable=False)
    affects_gross_profit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=100, nullable=False)

    parent: Mapped["AccountGroup | None"] = relationship(
        remote_side="AccountGroup.id",
        back_populates="children",
    )
    children: Mapped[list["AccountGroup"]] = relationship(back_populates="parent")
    ledgers: Mapped[list["Ledger"]] = relationship(back_populates="account_group")


class Ledger(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Company-specific accounting ledger master."""

    __tablename__ = "ledgers"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_ledgers_company_code"),
        UniqueConstraint("company_id", "name", name="uq_ledgers_company_name"),
        CheckConstraint(
            "ledger_type IN ("
            "'GENERAL', 'CASH', 'BANK', 'DEBTOR', 'CREDITOR', "
            "'TAX', 'EXPENSE', 'INCOME', 'ASSET', 'LIABILITY', 'EQUITY'"
            ")",
            name="ledger_valid_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE', 'ARCHIVED')",
            name="ledger_valid_status",
        ),
        CheckConstraint(
            "credit_limit IS NULL OR credit_limit >= 0",
            name="ledger_credit_limit_non_negative",
        ),
        CheckConstraint(
            "credit_days IS NULL OR credit_days >= 0",
            name="ledger_credit_days_non_negative",
        ),
        CheckConstraint(
            "tax_rate IS NULL OR (tax_rate >= 0 AND tax_rate <= 100)",
            name="ledger_tax_rate_range",
        ),
        Index("ix_ledgers_org_company_status", "organization_id", "company_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_group_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("account_groups.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    ledger_type: Mapped[str] = mapped_column(String(24), nullable=False, default="GENERAL")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    allow_cost_centre: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    maintain_bill_by_bill: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    credit_limit: Mapped[Decimal | None] = mapped_column(MoneyNumeric, nullable=True)
    credit_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tax_registration_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pan: Mapped[str | None] = mapped_column(String(16), nullable=True)
    bank_account_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bank_ifsc: Mapped[str | None] = mapped_column(String(24), nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    tax_category: Mapped[str | None] = mapped_column(String(32), nullable=True)
    tax_rate: Mapped[Decimal | None] = mapped_column(
        Numeric(7, 4, asdecimal=True),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deactivated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    account_group: Mapped[AccountGroup] = relationship(back_populates="ledgers")
    opening_balances: Mapped[list["LedgerOpeningBalance"]] = relationship(
        back_populates="ledger",
        cascade="all, delete-orphan",
    )


class LedgerOpeningBalance(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-financial-year opening balance for a ledger with explicit Dr/Cr direction."""

    __tablename__ = "ledger_opening_balances"
    __table_args__ = (
        UniqueConstraint("financial_year_id", "ledger_id", name="uq_opening_balance_fy_ledger"),
        CheckConstraint("amount >= 0", name="opening_balance_amount_non_negative"),
        CheckConstraint("direction IN ('DEBIT', 'CREDIT')", name="opening_balance_valid_direction"),
        Index("ix_opening_balances_org_company_fy", "organization_id", "company_id", "financial_year_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
    )
    financial_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("financial_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ledgers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    direction: Mapped[str] = mapped_column(String(6), nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="MANUAL")
    migrated_from_fy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("financial_years.id", ondelete="SET NULL"),
        nullable=True,
    )
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    ledger: Mapped[Ledger] = relationship(back_populates="opening_balances")


class CostCategory(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Cost allocation dimension (e.g. Department, Project, Branch) per company."""

    __tablename__ = "cost_categories"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_cost_categories_company_code"),
        UniqueConstraint("company_id", "name", name="uq_cost_categories_company_name"),
        Index("ix_cost_categories_org_company", "organization_id", "company_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    allocate_revenue: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allocate_non_revenue: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    cost_centres: Mapped[list["CostCentre"]] = relationship(back_populates="category")


class CostCentre(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Hierarchical cost centre belonging to a cost category and company."""

    __tablename__ = "cost_centres"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_cost_centres_company_code"),
        UniqueConstraint("company_id", "name", name="uq_cost_centres_company_name"),
        Index("ix_cost_centres_org_company_cat", "organization_id", "company_id", "category_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cost_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cost_centres.id", ondelete="RESTRICT"),
        nullable=True,
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    category: Mapped[CostCategory] = relationship(back_populates="cost_centres")
    parent: Mapped["CostCentre | None"] = relationship(
        remote_side="CostCentre.id",
        back_populates="children",
    )
    children: Mapped[list["CostCentre"]] = relationship(back_populates="parent")
