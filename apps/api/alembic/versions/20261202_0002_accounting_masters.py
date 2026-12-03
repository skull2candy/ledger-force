"""Accounting masters: account groups, ledgers, opening balances, cost categories, cost centres."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0002"
down_revision: str | None = "20261202_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "account_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("classification", sa.String(length=16), nullable=False),
        sa.Column("nature", sa.String(length=8), nullable=False),
        sa.Column("affects_gross_profit", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("100")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "classification IN ('ASSET', 'LIABILITY', 'EQUITY', 'INCOME', 'EXPENSE')",
            name=op.f("ck_account_groups_account_group_valid_classification"),
        ),
        sa.CheckConstraint(
            "nature IN ('DEBIT', 'CREDIT')",
            name=op.f("ck_account_groups_account_group_valid_nature"),
        ),
        sa.CheckConstraint(
            "(classification IN ('ASSET', 'EXPENSE') AND nature = 'DEBIT') OR "
            "(classification IN ('LIABILITY', 'EQUITY', 'INCOME') AND nature = 'CREDIT')",
            name=op.f("ck_account_groups_account_group_classification_nature_match"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_account_groups_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_account_groups_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["account_groups.id"],
            name=op.f("fk_account_groups_parent_id_account_groups"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_account_groups")),
        sa.UniqueConstraint("company_id", "code", name="uq_account_groups_company_code"),
        sa.UniqueConstraint("company_id", "name", name="uq_account_groups_company_name"),
    )
    op.create_index(op.f("ix_account_groups_company_id"), "account_groups", ["company_id"])
    op.create_index("ix_account_groups_org_company", "account_groups", ["organization_id", "company_id"])

    op.create_table(
        "ledgers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("account_group_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("ledger_type", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("allow_cost_centre", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("maintain_bill_by_bill", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("credit_limit", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("credit_days", sa.Integer(), nullable=True),
        sa.Column("tax_registration_id", sa.String(length=32), nullable=True),
        sa.Column("pan", sa.String(length=16), nullable=True),
        sa.Column("bank_account_number", sa.String(length=64), nullable=True),
        sa.Column("bank_ifsc", sa.String(length=24), nullable=True),
        sa.Column("bank_name", sa.String(length=120), nullable=True),
        sa.Column("tax_category", sa.String(length=32), nullable=True),
        sa.Column("tax_rate", sa.Numeric(precision=7, scale=4), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "ledger_type IN ('GENERAL', 'CASH', 'BANK', 'DEBTOR', 'CREDITOR', "
            "'TAX', 'EXPENSE', 'INCOME', 'ASSET', 'LIABILITY', 'EQUITY')",
            name=op.f("ck_ledgers_ledger_valid_type"),
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE', 'ARCHIVED')",
            name=op.f("ck_ledgers_ledger_valid_status"),
        ),
        sa.CheckConstraint(
            "credit_limit IS NULL OR credit_limit >= 0",
            name=op.f("ck_ledgers_ledger_credit_limit_non_negative"),
        ),
        sa.CheckConstraint(
            "credit_days IS NULL OR credit_days >= 0",
            name=op.f("ck_ledgers_ledger_credit_days_non_negative"),
        ),
        sa.CheckConstraint(
            "tax_rate IS NULL OR (tax_rate >= 0 AND tax_rate <= 100)",
            name=op.f("ck_ledgers_ledger_tax_rate_range"),
        ),
        sa.ForeignKeyConstraint(
            ["account_group_id"],
            ["account_groups.id"],
            name=op.f("fk_ledgers_account_group_id_account_groups"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_ledgers_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["deactivated_by_user_id"],
            ["users.id"],
            name=op.f("fk_ledgers_deactivated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ledgers_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ledgers")),
        sa.UniqueConstraint("company_id", "code", name="uq_ledgers_company_code"),
        sa.UniqueConstraint("company_id", "name", name="uq_ledgers_company_name"),
    )
    op.create_index(op.f("ix_ledgers_account_group_id"), "ledgers", ["account_group_id"])
    op.create_index(op.f("ix_ledgers_company_id"), "ledgers", ["company_id"])
    op.create_index("ix_ledgers_org_company_status", "ledgers", ["organization_id", "company_id", "status"])

    op.create_table(
        "ledger_opening_balances",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("direction", sa.String(length=6), nullable=False),
        sa.Column("source", sa.String(length=24), nullable=False, server_default=sa.text("'MANUAL'")),
        sa.Column("migrated_from_fy_id", sa.Uuid(), nullable=True),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_ledger_opening_balances_opening_balance_amount_non_negative")),
        sa.CheckConstraint(
            "direction IN ('DEBIT', 'CREDIT')",
            name=op.f("ck_ledger_opening_balances_opening_balance_valid_direction"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_ledger_opening_balances_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_ledger_opening_balances_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["financial_year_id"],
            ["financial_years.id"],
            name=op.f("fk_ledger_opening_balances_financial_year_id_financial_years"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ledger_id"],
            ["ledgers.id"],
            name=op.f("fk_ledger_opening_balances_ledger_id_ledgers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["migrated_from_fy_id"],
            ["financial_years.id"],
            name=op.f("fk_ledger_opening_balances_migrated_from_fy_id_financial_years"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ledger_opening_balances_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ledger_opening_balances")),
        sa.UniqueConstraint("financial_year_id", "ledger_id", name="uq_opening_balance_fy_ledger"),
    )
    op.create_index(op.f("ix_ledger_opening_balances_financial_year_id"), "ledger_opening_balances", ["financial_year_id"])
    op.create_index(op.f("ix_ledger_opening_balances_ledger_id"), "ledger_opening_balances", ["ledger_id"])
    op.create_index(
        "ix_opening_balances_org_company_fy",
        "ledger_opening_balances",
        ["organization_id", "company_id", "financial_year_id"],
    )

    op.create_table(
        "cost_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("allocate_revenue", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("allocate_non_revenue", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_cost_categories_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_cost_categories_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cost_categories")),
        sa.UniqueConstraint("company_id", "code", name="uq_cost_categories_company_code"),
        sa.UniqueConstraint("company_id", "name", name="uq_cost_categories_company_name"),
    )
    op.create_index(op.f("ix_cost_categories_company_id"), "cost_categories", ["company_id"])
    op.create_index("ix_cost_categories_org_company", "cost_categories", ["organization_id", "company_id"])

    op.create_table(
        "cost_centres",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["cost_categories.id"],
            name=op.f("fk_cost_centres_category_id_cost_categories"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_cost_centres_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_cost_centres_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["cost_centres.id"],
            name=op.f("fk_cost_centres_parent_id_cost_centres"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cost_centres")),
        sa.UniqueConstraint("company_id", "code", name="uq_cost_centres_company_code"),
        sa.UniqueConstraint("company_id", "name", name="uq_cost_centres_company_name"),
    )
    op.create_index(op.f("ix_cost_centres_category_id"), "cost_centres", ["category_id"])
    op.create_index(op.f("ix_cost_centres_company_id"), "cost_centres", ["company_id"])
    op.create_index("ix_cost_centres_org_company_cat", "cost_centres", ["organization_id", "company_id", "category_id"])


def downgrade() -> None:
    op.drop_index("ix_cost_centres_org_company_cat", table_name="cost_centres")
    op.drop_index(op.f("ix_cost_centres_company_id"), table_name="cost_centres")
    op.drop_index(op.f("ix_cost_centres_category_id"), table_name="cost_centres")
    op.drop_table("cost_centres")

    op.drop_index("ix_cost_categories_org_company", table_name="cost_categories")
    op.drop_index(op.f("ix_cost_categories_company_id"), table_name="cost_categories")
    op.drop_table("cost_categories")

    op.drop_index("ix_opening_balances_org_company_fy", table_name="ledger_opening_balances")
    op.drop_index(op.f("ix_ledger_opening_balances_ledger_id"), table_name="ledger_opening_balances")
    op.drop_index(op.f("ix_ledger_opening_balances_financial_year_id"), table_name="ledger_opening_balances")
    op.drop_table("ledger_opening_balances")

    op.drop_index("ix_ledgers_org_company_status", table_name="ledgers")
    op.drop_index(op.f("ix_ledgers_company_id"), table_name="ledgers")
    op.drop_index(op.f("ix_ledgers_account_group_id"), table_name="ledgers")
    op.drop_table("ledgers")

    op.drop_index("ix_account_groups_org_company", table_name="account_groups")
    op.drop_index(op.f("ix_account_groups_company_id"), table_name="account_groups")
    op.drop_table("account_groups")
