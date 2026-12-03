"""Configurable financial statement and cash-flow account mapping models."""

import uuid

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ReportAccountMapping(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-company configurable mapping from AccountGroup or Ledger to statement sections and Cash/Fund flow."""

    __tablename__ = "report_account_mappings"
    __table_args__ = (
        CheckConstraint(
            "(account_group_id IS NOT NULL AND ledger_id IS NULL) OR "
            "(account_group_id IS NULL AND ledger_id IS NOT NULL)",
            name="report_mapping_single_target",
        ),
        CheckConstraint(
            "statement_section IN ("
            "'EQUITY_SHARE_CAPITAL', 'EQUITY_RESERVES', "
            "'NON_CURRENT_LIABILITY', 'CURRENT_LIABILITY', "
            "'NON_CURRENT_ASSET', 'CURRENT_ASSET', "
            "'REVENUE_OPERATIONS', 'OTHER_INCOME', "
            "'COST_OF_GOODS_OR_DIRECT_EXPENSE', 'OPERATING_INDIRECT_EXPENSE', 'UNMAPPED'"
            ")",
            name="report_mapping_valid_section",
        ),
        CheckConstraint(
            "cash_flow_activity IN ('OPERATING', 'INVESTING', 'FINANCING', 'CASH_EQUIVALENT', 'NON_CASH')",
            name="report_mapping_valid_cf_activity",
        ),
        UniqueConstraint("company_id", "account_group_id", name="uq_report_map_company_group"),
        UniqueConstraint("company_id", "ledger_id", name="uq_report_map_company_ledger"),
        Index("ix_report_mappings_org_company", "organization_id", "company_id"),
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
    account_group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("account_groups.id", ondelete="CASCADE"),
        nullable=True,
    )
    ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ledgers.id", ondelete="CASCADE"),
        nullable=True,
    )
    statement_section: Mapped[str] = mapped_column(String(40), nullable=False)
    cash_flow_activity: Mapped[str] = mapped_column(String(24), nullable=False, default="OPERATING")
    is_working_capital: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
