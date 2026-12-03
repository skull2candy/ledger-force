"""Branches, configurable report account mappings, and branch_id linkage on vouchers/journal_entries."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0004"
down_revision: str | None = "20261202_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "branches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("state_code", sa.String(length=8), nullable=True),
        sa.Column("is_head_office", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_branches_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_branches_organization_id_organizations"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_branches")),
        sa.UniqueConstraint("company_id", "code", name="uq_branches_company_code"),
        sa.UniqueConstraint("company_id", "name", name="uq_branches_company_name"),
    )
    op.create_index(op.f("ix_branches_company_id"), "branches", ["company_id"])
    op.create_index("ix_branches_org_company", "branches", ["organization_id", "company_id"])

    op.add_column("vouchers", sa.Column("branch_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_vouchers_branch_id"), "vouchers", ["branch_id"])
    op.create_foreign_key(
        op.f("fk_vouchers_branch_id_branches"),
        "vouchers",
        "branches",
        ["branch_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.add_column("journal_entries", sa.Column("branch_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_journal_entries_branch_id"), "journal_entries", ["branch_id"])
    op.create_foreign_key(
        op.f("fk_journal_entries_branch_id_branches"),
        "journal_entries",
        "branches",
        ["branch_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "report_account_mappings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("account_group_id", sa.Uuid(), nullable=True),
        sa.Column("ledger_id", sa.Uuid(), nullable=True),
        sa.Column("statement_section", sa.String(length=40), nullable=False),
        sa.Column("cash_flow_activity", sa.String(length=24), nullable=False, server_default=sa.text("'OPERATING'")),
        sa.Column("is_working_capital", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(account_group_id IS NOT NULL AND ledger_id IS NULL) OR "
            "(account_group_id IS NULL AND ledger_id IS NOT NULL)",
            name=op.f("ck_report_account_mappings_report_mapping_single_target"),
        ),
        sa.CheckConstraint(
            "statement_section IN ("
            "'EQUITY_SHARE_CAPITAL', 'EQUITY_RESERVES', "
            "'NON_CURRENT_LIABILITY', 'CURRENT_LIABILITY', "
            "'NON_CURRENT_ASSET', 'CURRENT_ASSET', "
            "'REVENUE_OPERATIONS', 'OTHER_INCOME', "
            "'COST_OF_GOODS_OR_DIRECT_EXPENSE', 'OPERATING_INDIRECT_EXPENSE', 'UNMAPPED')",
            name=op.f("ck_report_account_mappings_report_mapping_valid_section"),
        ),
        sa.CheckConstraint(
            "cash_flow_activity IN ('OPERATING', 'INVESTING', 'FINANCING', 'CASH_EQUIVALENT', 'NON_CASH')",
            name=op.f("ck_report_account_mappings_report_mapping_valid_cf_activity"),
        ),
        sa.ForeignKeyConstraint(["account_group_id"], ["account_groups.id"], name=op.f("fk_report_account_mappings_account_group_id_account_groups"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_report_account_mappings_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ledger_id"], ["ledgers.id"], name=op.f("fk_report_account_mappings_ledger_id_ledgers"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_report_account_mappings_organization_id_organizations"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_account_mappings")),
        sa.UniqueConstraint("company_id", "account_group_id", name="uq_report_map_company_group"),
        sa.UniqueConstraint("company_id", "ledger_id", name="uq_report_map_company_ledger"),
    )
    op.create_index(op.f("ix_report_account_mappings_company_id"), "report_account_mappings", ["company_id"])
    op.create_index("ix_report_mappings_org_company", "report_account_mappings", ["organization_id", "company_id"])


def downgrade() -> None:
    op.drop_index("ix_report_mappings_org_company", table_name="report_account_mappings")
    op.drop_index(op.f("ix_report_account_mappings_company_id"), table_name="report_account_mappings")
    op.drop_table("report_account_mappings")

    op.drop_constraint(op.f("fk_journal_entries_branch_id_branches"), "journal_entries", type_="foreignkey")
    op.drop_index(op.f("ix_journal_entries_branch_id"), table_name="journal_entries")
    op.drop_column("journal_entries", "branch_id")

    op.drop_constraint(op.f("fk_vouchers_branch_id_branches"), "vouchers", type_="foreignkey")
    op.drop_index(op.f("ix_vouchers_branch_id"), table_name="vouchers")
    op.drop_column("vouchers", "branch_id")

    op.drop_index("ix_branches_org_company", table_name="branches")
    op.drop_index(op.f("ix_branches_company_id"), table_name="branches")
    op.drop_table("branches")
