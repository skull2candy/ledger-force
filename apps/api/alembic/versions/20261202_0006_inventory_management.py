"""Inventory Management tables, FIFO/Weighted Avg cost layers, BOMs, and GST line linkage."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0006"
down_revision: str | None = "20261202_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inventory_company_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("default_valuation_method", sa.String(length=20), nullable=False, server_default=sa.text("'FIFO'")),
        sa.Column("negative_stock_policy", sa.String(length=12), nullable=False, server_default=sa.text("'BLOCK'")),
        sa.Column("inventory_gl_mode", sa.String(length=16), nullable=False, server_default=sa.text("'PERPETUAL'")),
        sa.Column("default_inventory_asset_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("default_cogs_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("default_stock_adjustment_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("default_manufacturing_wip_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("default_opening_stock_equity_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("default_valuation_method IN ('FIFO', 'WEIGHTED_AVG')", name="inv_settings_valid_valuation"),
        sa.CheckConstraint("negative_stock_policy IN ('BLOCK', 'WARN', 'ALLOW')", name="inv_settings_valid_neg_policy"),
        sa.CheckConstraint("inventory_gl_mode IN ('PERPETUAL', 'PERIODIC')", name="inv_settings_valid_gl_mode"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["default_cogs_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["default_inventory_asset_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["default_manufacturing_wip_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["default_opening_stock_equity_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["default_stock_adjustment_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", name="uq_inv_settings_company"),
    )

    op.create_table(
        "stock_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_id"], ["stock_groups.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "code", name="uq_stock_group_company_code"),
    )
    op.create_index("ix_stock_groups_company_id", "stock_groups", ["company_id"])

    op.create_table(
        "stock_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "code", name="uq_stock_category_company_code"),
    )
    op.create_index("ix_stock_categories_company_id", "stock_categories", ["company_id"])

    op.create_table(
        "units_of_measure",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("symbol", sa.String(length=16), nullable=False),
        sa.Column("formal_name", sa.String(length=80), nullable=False),
        sa.Column("uqc", sa.String(length=12), nullable=False, server_default=sa.text("'NOS'")),
        sa.Column("decimal_places", sa.Integer(), nullable=False, server_default=sa.text("2")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decimal_places >= 0 AND decimal_places <= 4", name="uom_decimal_places_range"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "symbol", name="uq_uom_company_symbol"),
    )
    op.create_index("ix_units_of_measure_company_id", "units_of_measure", ["company_id"])

    op.create_table(
        "godowns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=True),
        sa.Column("state_code", sa.String(length=2), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_id"], ["godowns.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "code", name="uq_godown_company_code"),
    )
    op.create_index("ix_godowns_company_id", "godowns", ["company_id"])

    op.create_table(
        "stock_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("stock_group_id", sa.Uuid(), nullable=True),
        sa.Column("stock_category_id", sa.Uuid(), nullable=True),
        sa.Column("base_unit_id", sa.Uuid(), nullable=False),
        sa.Column("hsn_sac_id", sa.Uuid(), nullable=True),
        sa.Column("item_type", sa.String(length=20), nullable=False, server_default=sa.text("'GOODS'")),
        sa.Column("valuation_method", sa.String(length=20), nullable=False, server_default=sa.text("'FIFO'")),
        sa.Column("negative_stock_policy", sa.String(length=12), nullable=False, server_default=sa.text("'INHERIT'")),
        sa.Column("track_batches", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("track_expiry", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("track_serials", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reorder_level", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("reorder_quantity", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("standard_cost", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("standard_selling_price", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("inventory_asset_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("cogs_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("item_type IN ('GOODS', 'RAW_MATERIAL', 'FINISHED_GOOD', 'CONSUMABLE', 'SERVICE')", name="stock_item_valid_type"),
        sa.CheckConstraint("valuation_method IN ('FIFO', 'WEIGHTED_AVG')", name="stock_item_valid_valuation"),
        sa.CheckConstraint("negative_stock_policy IN ('INHERIT', 'BLOCK', 'WARN', 'ALLOW')", name="stock_item_valid_neg_policy"),
        sa.CheckConstraint("reorder_level >= 0 AND reorder_quantity >= 0", name="stock_item_reorder_non_neg"),
        sa.ForeignKeyConstraint(["base_unit_id"], ["units_of_measure.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["cogs_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hsn_sac_id"], ["hsn_sac_codes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["inventory_asset_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["stock_category_id"], ["stock_categories.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["stock_group_id"], ["stock_groups.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "sku", name="uq_stock_item_company_sku"),
    )
    op.create_index("ix_stock_items_company_id", "stock_items", ["company_id"])

    op.create_table(
        "unit_conversions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column("from_unit_id", sa.Uuid(), nullable=False),
        sa.Column("to_unit_id", sa.Uuid(), nullable=False),
        sa.Column("factor", sa.Numeric(18, 6), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("factor > 0", name="uom_conv_positive_factor"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["from_unit_id"], ["units_of_measure.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["item_id"], ["stock_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["to_unit_id"], ["units_of_measure.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "item_id", "from_unit_id", "to_unit_id", name="uq_uom_conversion_tuple"),
    )
    op.create_index("ix_unit_conversions_company_id", "unit_conversions", ["company_id"])

    op.create_table(
        "stock_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("batch_number", sa.String(length=64), nullable=False),
        sa.Column("mfg_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["item_id"], ["stock_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "item_id", "batch_number", name="uq_stock_batch_company_item_num"),
    )
    op.create_index("ix_stock_batch_expiry", "stock_batches", ["company_id", "expiry_date"])

    op.create_table(
        "stock_serials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("serial_number", sa.String(length=96), nullable=False),
        sa.Column("current_godown_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'IN_STOCK'")),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("acquired_movement_id", sa.Uuid(), nullable=True),
        sa.Column("last_movement_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('IN_STOCK', 'ISSUED', 'CONSUMED', 'SCRAPPED')", name="stock_serial_valid_status"),
        sa.ForeignKeyConstraint(["batch_id"], ["stock_batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["current_godown_id"], ["godowns.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["item_id"], ["stock_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "item_id", "serial_number", name="uq_stock_serial_company_item_num"),
    )
    op.create_index("ix_stock_serial_lookup", "stock_serials", ["company_id", "item_id", "current_godown_id", "status"])

    op.create_table(
        "stock_balances",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("godown_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("batch_key", sa.String(length=40), nullable=False, server_default=sa.text("''")),
        sa.Column("qty_on_hand", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("avg_unit_cost", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("stock_value", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["stock_batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["godown_id"], ["godowns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["item_id"], ["stock_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "item_id", "godown_id", "batch_key", name="uq_stock_balance_bucket"),
    )
    op.create_index("ix_stock_balance_lookup", "stock_balances", ["company_id", "item_id", "godown_id"])

    op.create_table(
        "inventory_document_sequences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("document_type", sa.String(length=32), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("next_number", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("padding", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("next_number >= 1", name="inv_seq_next_positive"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "financial_year_id", "document_type", name="uq_inv_seq_company_fy_type"),
    )

    op.create_table(
        "bills_of_materials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("bom_code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("finished_item_id", sa.Uuid(), nullable=False),
        sa.Column("output_quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("output_unit_id", sa.Uuid(), nullable=False),
        sa.Column("default_godown_id", sa.Uuid(), nullable=True),
        sa.Column("additional_cost_per_batch", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("output_quantity > 0", name="bom_output_qty_positive"),
        sa.CheckConstraint("additional_cost_per_batch >= 0", name="bom_addl_cost_non_neg"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["default_godown_id"], ["godowns.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["finished_item_id"], ["stock_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["output_unit_id"], ["units_of_measure.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "bom_code", "version", name="uq_bom_company_code_version"),
    )
    op.create_index("ix_bills_of_materials_company_id", "bills_of_materials", ["company_id"])

    op.create_table(
        "bom_components",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("bom_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("component_item_id", sa.Uuid(), nullable=False),
        sa.Column("quantity_per_batch", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("scrap_percent", sa.Numeric(7, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("default_godown_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity_per_batch > 0", name="bom_comp_qty_positive"),
        sa.CheckConstraint("scrap_percent >= 0 AND scrap_percent < 100", name="bom_comp_scrap_valid"),
        sa.ForeignKeyConstraint(["bom_id"], ["bills_of_materials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["component_item_id"], ["stock_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["default_godown_id"], ["godowns.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unit_id"], ["units_of_measure.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bom_id", "line_number", name="uq_bom_comp_line"),
    )

    op.create_table(
        "inventory_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("document_type", sa.String(length=32), nullable=False),
        sa.Column("document_number", sa.String(length=48), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'DRAFT'")),
        sa.Column("document_date", sa.Date(), nullable=False),
        sa.Column("reference_number", sa.String(length=64), nullable=True),
        sa.Column("bom_id", sa.Uuid(), nullable=True),
        sa.Column("production_batches", sa.Numeric(18, 4), nullable=True),
        sa.Column("additional_manufacturing_cost", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("voucher_id", sa.Uuid(), nullable=True),
        sa.Column("reversed_document_id", sa.Uuid(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=96), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("total_in_value", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("total_out_value", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("posted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "document_type IN ('OPENING_STOCK', 'STOCK_RECEIPT', 'STOCK_ISSUE', 'STOCK_TRANSFER', "
            "'STOCK_ADJUSTMENT', 'PHYSICAL_VERIFICATION', 'STOCK_JOURNAL', 'MANUFACTURING_JOURNAL')",
            name="inv_doc_valid_type",
        ),
        sa.CheckConstraint("status IN ('DRAFT', 'POSTED', 'REVERSED')", name="inv_doc_valid_status"),
        sa.ForeignKeyConstraint(["bom_id"], ["bills_of_materials.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["posted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reversed_document_id"], ["inventory_documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "idempotency_key", name="uq_inv_doc_idempotency"),
    )
    op.create_index("ix_inv_doc_company_date", "inventory_documents", ["company_id", "document_date"])

    op.create_table(
        "inventory_document_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("line_role", sa.String(length=20), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("source_godown_id", sa.Uuid(), nullable=True),
        sa.Column("destination_godown_id", sa.Uuid(), nullable=True),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("batch_number", sa.String(length=64), nullable=True),
        sa.Column("mfg_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("serial_numbers_json", sa.Text(), nullable=True),
        sa.Column("txn_quantity", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("txn_unit_id", sa.Uuid(), nullable=False),
        sa.Column("conversion_factor", sa.Numeric(18, 6), nullable=False, server_default=sa.text("1")),
        sa.Column("base_quantity", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("total_cost", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("physical_counted_qty", sa.Numeric(18, 4), nullable=True),
        sa.Column("book_qty_snapshot", sa.Numeric(18, 4), nullable=True),
        sa.Column("variance_qty", sa.Numeric(18, 4), nullable=True),
        sa.Column("adjustment_reason", sa.String(length=200), nullable=True),
        sa.Column("contra_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("line_role IN ('IN', 'OUT', 'TRANSFER', 'PHYSICAL_COUNT', 'CONSUMPTION', 'PRODUCTION')", name="inv_line_valid_role"),
        sa.ForeignKeyConstraint(["batch_id"], ["stock_batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["contra_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["destination_godown_id"], ["godowns.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_id"], ["inventory_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["item_id"], ["stock_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_godown_id"], ["godowns.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["txn_unit_id"], ["units_of_measure.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "line_number", name="uq_inv_doc_line_num"),
    )

    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=24), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("source_number", sa.String(length=64), nullable=False),
        sa.Column("source_line_id", sa.Uuid(), nullable=True),
        sa.Column("movement_date", sa.Date(), nullable=False),
        sa.Column("movement_type", sa.String(length=32), nullable=False),
        sa.Column("direction", sa.String(length=3), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("godown_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("serial_numbers_json", sa.Text(), nullable=True),
        sa.Column("txn_quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("txn_unit_id", sa.Uuid(), nullable=False),
        sa.Column("conversion_factor", sa.Numeric(18, 6), nullable=False),
        sa.Column("base_quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("total_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("running_qty_after", sa.Numeric(18, 4), nullable=False),
        sa.Column("running_value_after", sa.Numeric(18, 4), nullable=False),
        sa.Column("warning_flags", sa.String(length=255), nullable=True),
        sa.Column("voucher_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("direction IN ('IN', 'OUT')", name="stock_mov_valid_dir"),
        sa.CheckConstraint("base_quantity > 0", name="stock_mov_base_qty_positive"),
        sa.CheckConstraint("total_cost >= 0", name="stock_mov_total_cost_non_neg"),
        sa.ForeignKeyConstraint(["batch_id"], ["stock_batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["godown_id"], ["godowns.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["item_id"], ["stock_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["txn_unit_id"], ["units_of_measure.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stock_mov_company_item_date", "stock_movements", ["company_id", "item_id", "movement_date"])
    op.create_index("ix_stock_mov_source", "stock_movements", ["company_id", "source_type", "source_id"])

    op.create_table(
        "inventory_cost_layers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("godown_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("batch_key", sa.String(length=40), nullable=False, server_default=sa.text("''")),
        sa.Column("source_movement_id", sa.Uuid(), nullable=False),
        sa.Column("receipt_date", sa.Date(), nullable=False),
        sa.Column("original_qty", sa.Numeric(18, 4), nullable=False),
        sa.Column("remaining_qty", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("remaining_value", sa.Numeric(18, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("original_qty > 0", name="inv_layer_orig_positive"),
        sa.CheckConstraint("remaining_qty >= 0", name="inv_layer_rem_non_neg"),
        sa.ForeignKeyConstraint(["batch_id"], ["stock_batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["godown_id"], ["godowns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["item_id"], ["stock_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_movement_id"], ["stock_movements.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_inv_layer_fifo_scan", "inventory_cost_layers", ["company_id", "item_id", "godown_id", "batch_key", "receipt_date"])

    op.create_table(
        "inventory_cost_allocations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("out_movement_id", sa.Uuid(), nullable=False),
        sa.Column("layer_id", sa.Uuid(), nullable=False),
        sa.Column("allocated_qty", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("allocated_value", sa.Numeric(18, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("allocated_qty > 0", name="inv_alloc_qty_positive"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["layer_id"], ["inventory_cost_layers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["out_movement_id"], ["stock_movements.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.add_column("gst_invoice_lines", sa.Column("stock_item_id", sa.Uuid(), nullable=True))
    op.add_column("gst_invoice_lines", sa.Column("godown_id", sa.Uuid(), nullable=True))
    op.add_column("gst_invoice_lines", sa.Column("batch_id", sa.Uuid(), nullable=True))
    op.add_column("gst_invoice_lines", sa.Column("txn_unit_id", sa.Uuid(), nullable=True))
    op.add_column("gst_invoice_lines", sa.Column("serial_numbers_json", sa.Text(), nullable=True))
    op.create_foreign_key("fk_gst_line_stock_item", "gst_invoice_lines", "stock_items", ["stock_item_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_gst_line_godown", "gst_invoice_lines", "godowns", ["godown_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_gst_line_batch", "gst_invoice_lines", "stock_batches", ["batch_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_gst_line_txn_unit", "gst_invoice_lines", "units_of_measure", ["txn_unit_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint("fk_gst_line_txn_unit", "gst_invoice_lines", type_="foreignkey")
    op.drop_constraint("fk_gst_line_batch", "gst_invoice_lines", type_="foreignkey")
    op.drop_constraint("fk_gst_line_godown", "gst_invoice_lines", type_="foreignkey")
    op.drop_constraint("fk_gst_line_stock_item", "gst_invoice_lines", type_="foreignkey")
    op.drop_column("gst_invoice_lines", "serial_numbers_json")
    op.drop_column("gst_invoice_lines", "txn_unit_id")
    op.drop_column("gst_invoice_lines", "batch_id")
    op.drop_column("gst_invoice_lines", "godown_id")
    op.drop_column("gst_invoice_lines", "stock_item_id")

    op.drop_table("inventory_cost_allocations")
    op.drop_index("ix_inv_layer_fifo_scan", table_name="inventory_cost_layers")
    op.drop_table("inventory_cost_layers")
    op.drop_index("ix_stock_mov_source", table_name="stock_movements")
    op.drop_index("ix_stock_mov_company_item_date", table_name="stock_movements")
    op.drop_table("stock_movements")
    op.drop_table("inventory_document_lines")
    op.drop_index("ix_inv_doc_company_date", table_name="inventory_documents")
    op.drop_table("inventory_documents")
    op.drop_table("bom_components")
    op.drop_index("ix_bills_of_materials_company_id", table_name="bills_of_materials")
    op.drop_table("bills_of_materials")
    op.drop_table("inventory_document_sequences")
    op.drop_index("ix_stock_balance_lookup", table_name="stock_balances")
    op.drop_table("stock_balances")
    op.drop_index("ix_stock_serial_lookup", table_name="stock_serials")
    op.drop_table("stock_serials")
    op.drop_index("ix_stock_batch_expiry", table_name="stock_batches")
    op.drop_table("stock_batches")
    op.drop_index("ix_unit_conversions_company_id", table_name="unit_conversions")
    op.drop_table("unit_conversions")
    op.drop_index("ix_stock_items_company_id", table_name="stock_items")
    op.drop_table("stock_items")
    op.drop_index("ix_godowns_company_id", table_name="godowns")
    op.drop_table("godowns")
    op.drop_index("ix_units_of_measure_company_id", table_name="units_of_measure")
    op.drop_table("units_of_measure")
    op.drop_index("ix_stock_categories_company_id", table_name="stock_categories")
    op.drop_table("stock_categories")
    op.drop_index("ix_stock_groups_company_id", table_name="stock_groups")
    op.drop_table("stock_groups")
    op.drop_table("inventory_company_settings")
