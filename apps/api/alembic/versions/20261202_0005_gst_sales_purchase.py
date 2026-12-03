"""Indian GST settings, party masters, HSN/SAC, versioned tax rules, invoices, and reconciliation."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0005"
down_revision: str | None = "20261202_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "gst_company_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("gstin", sa.String(length=15), nullable=True),
        sa.Column("state_code", sa.String(length=2), nullable=True),
        sa.Column("registration_type", sa.String(length=24), nullable=False, server_default=sa.text("'REGULAR'")),
        sa.Column("output_cgst_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("output_sgst_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("output_igst_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("output_cess_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("input_cgst_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("input_sgst_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("input_igst_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("input_cess_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("rcm_cgst_payable_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("rcm_sgst_payable_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("rcm_igst_payable_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("rcm_cess_payable_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("round_off_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("e_invoice_threshold_note", sa.Text(), nullable=True),
        sa.Column("eway_bill_threshold_note", sa.Text(), nullable=True),
        sa.Column("rule_verification_status", sa.String(length=32), nullable=False, server_default=sa.text("'UNVERIFIED_USER_CONFIGURED'")),
        sa.Column("verified_by_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "registration_type IN ('REGULAR', 'COMPOSITION', 'UNREGISTERED', 'SEZ_WITH_PAY', 'SEZ_WITHOUT_PAY', 'OVERSEAS', 'DEEMED_EXPORT')",
            name=op.f("ck_gst_company_settings_gst_settings_valid_reg_type"),
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_gst_company_settings_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_gst_company_settings_organization_id_organizations"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gst_company_settings")),
        sa.UniqueConstraint("company_id", name="uq_gst_settings_company"),
    )

    op.create_table(
        "gst_parties",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("party_type", sa.String(length=16), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("legal_name", sa.String(length=200), nullable=False),
        sa.Column("trade_name", sa.String(length=200), nullable=True),
        sa.Column("registration_type", sa.String(length=24), nullable=False),
        sa.Column("gstin", sa.String(length=15), nullable=True),
        sa.Column("pan", sa.String(length=10), nullable=True),
        sa.Column("state_code", sa.String(length=2), nullable=True),
        sa.Column("billing_address", sa.Text(), nullable=True),
        sa.Column("shipping_address", sa.Text(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("credit_days", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("party_type IN ('CUSTOMER', 'SUPPLIER', 'BOTH')", name=op.f("ck_gst_parties_gst_party_valid_type")),
        sa.CheckConstraint(
            "registration_type IN ('REGULAR', 'COMPOSITION', 'UNREGISTERED', 'SEZ_WITH_PAY', 'SEZ_WITHOUT_PAY', 'OVERSEAS', 'DEEMED_EXPORT')",
            name=op.f("ck_gst_parties_gst_party_valid_reg_type"),
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_gst_parties_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ledger_id"], ["ledgers.id"], name=op.f("fk_gst_parties_ledger_id_ledgers"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_gst_parties_organization_id_organizations"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gst_parties")),
        sa.UniqueConstraint("company_id", "code", name="uq_gst_parties_company_code"),
        sa.UniqueConstraint("company_id", "ledger_id", name="uq_gst_parties_company_ledger"),
    )
    op.create_index(op.f("ix_gst_parties_company_id"), "gst_parties", ["company_id"])
    op.create_index("ix_gst_parties_org_company", "gst_parties", ["organization_id", "company_id"])

    op.create_table(
        "hsn_sac_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=12), nullable=False),
        sa.Column("supply_type", sa.String(length=12), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False),
        sa.Column("uqc", sa.String(length=12), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("supply_type IN ('GOODS', 'SERVICES')", name=op.f("ck_hsn_sac_codes_hsn_sac_valid_supply_type")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_hsn_sac_codes_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_hsn_sac_codes_organization_id_organizations"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hsn_sac_codes")),
        sa.UniqueConstraint("company_id", "code", name="uq_hsn_sac_company_code"),
    )
    op.create_index(op.f("ix_hsn_sac_codes_company_id"), "hsn_sac_codes", ["company_id"])

    op.create_table(
        "gst_tax_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("rule_code", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("hsn_sac_id", sa.Uuid(), nullable=True),
        sa.Column("supply_type", sa.String(length=12), nullable=False),
        sa.Column("taxability", sa.String(length=16), nullable=False),
        sa.Column("cgst_rate", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("sgst_rate", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("igst_rate", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("cess_rate", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("is_reverse_charge_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("itc_eligible_default", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("notification_reference", sa.String(length=160), nullable=True),
        sa.Column("verification_status", sa.String(length=24), nullable=False, server_default=sa.text("'PENDING_VERIFICATION'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("supply_type IN ('GOODS', 'SERVICES', 'ALL')", name=op.f("ck_gst_tax_rules_gst_rule_valid_supply_type")),
        sa.CheckConstraint("taxability IN ('TAXABLE', 'EXEMPT', 'NIL_RATED', 'NON_GST')", name=op.f("ck_gst_tax_rules_gst_rule_valid_taxability")),
        sa.CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name=op.f("ck_gst_tax_rules_gst_rule_valid_dates")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_gst_tax_rules_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hsn_sac_id"], ["hsn_sac_codes.id"], name=op.f("fk_gst_tax_rules_hsn_sac_id_hsn_sac_codes"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_gst_tax_rules_organization_id_organizations"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gst_tax_rules")),
        sa.UniqueConstraint("company_id", "rule_code", "version", name="uq_gst_rule_company_code_ver"),
    )
    op.create_index(op.f("ix_gst_tax_rules_company_id"), "gst_tax_rules", ["company_id"])
    op.create_index("ix_gst_rules_company_effective", "gst_tax_rules", ["company_id", "effective_from", "effective_to"])

    op.create_table(
        "gst_document_sequences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("document_type", sa.String(length=20), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("next_number", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("padding", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gst_document_sequences")),
        sa.UniqueConstraint("company_id", "financial_year_id", "document_type", name="uq_gst_seq_company_fy_type"),
    )

    op.create_table(
        "gst_invoices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("document_type", sa.String(length=20), nullable=False),
        sa.Column("document_number", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("document_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("party_id", sa.Uuid(), nullable=False),
        sa.Column("original_invoice_id", sa.Uuid(), nullable=True),
        sa.Column("supplier_invoice_number", sa.String(length=64), nullable=True),
        sa.Column("supplier_invoice_date", sa.Date(), nullable=True),
        sa.Column("place_of_supply_state_code", sa.String(length=2), nullable=False),
        sa.Column("company_state_code", sa.String(length=2), nullable=False),
        sa.Column("supply_scope", sa.String(length=16), nullable=False),
        sa.Column("pricing_mode", sa.String(length=16), nullable=False),
        sa.Column("is_reverse_charge", sa.Boolean(), nullable=False),
        sa.Column("itc_eligibility", sa.String(length=16), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("exchange_rate", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("gross_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("discount_total", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("taxable_value", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("cgst_total", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("sgst_total", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("igst_total", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("cess_total", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("round_off_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("grand_total", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=True),
        sa.Column("e_invoice_status", sa.String(length=32), nullable=False),
        sa.Column("irn", sa.String(length=64), nullable=True),
        sa.Column("eway_bill_status", sa.String(length=32), nullable=False),
        sa.Column("eway_bill_number", sa.String(length=32), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("posted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["original_invoice_id"], ["gst_invoices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["party_id"], ["gst_parties.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gst_invoices")),
        sa.UniqueConstraint("company_id", "financial_year_id", "document_type", "document_number", name="uq_gst_inv_company_fy_type_num"),
    )
    op.create_index(op.f("ix_gst_invoices_company_id"), "gst_invoices", ["company_id"])
    op.create_index("ix_gst_invoices_org_company_date", "gst_invoices", ["organization_id", "company_id", "document_date"])

    op.create_table(
        "gst_invoice_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("hsn_sac_id", sa.Uuid(), nullable=True),
        sa.Column("hsn_sac_code", sa.String(length=12), nullable=True),
        sa.Column("supply_type", sa.String(length=12), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False),
        sa.Column("account_ledger_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("uqc", sa.String(length=12), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("discount_percent", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("discount_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("tax_rule_id", sa.Uuid(), nullable=True),
        sa.Column("taxability", sa.String(length=16), nullable=False),
        sa.Column("cgst_rate", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("sgst_rate", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("igst_rate", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("cess_rate", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("taxable_value", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("cgst_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("sgst_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("igst_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("cess_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_ledger_id"], ["ledgers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hsn_sac_id"], ["hsn_sac_codes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["invoice_id"], ["gst_invoices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tax_rule_id"], ["gst_tax_rules.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gst_invoice_lines")),
        sa.UniqueConstraint("invoice_id", "line_number", name="uq_gst_inv_line_num"),
    )
    op.create_index(op.f("ix_gst_invoice_lines_invoice_id"), "gst_invoice_lines", ["invoice_id"])

    op.create_table(
        "gst_reconciliation_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("counterparty_gstin", sa.String(length=15), nullable=False),
        sa.Column("document_number", sa.String(length=64), nullable=False),
        sa.Column("document_date", sa.Date(), nullable=False),
        sa.Column("portal_taxable_value", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("portal_tax_total", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("books_taxable_value", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("books_tax_total", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("variance_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("match_status", sa.String(length=24), nullable=False),
        sa.Column("matched_invoice_id", sa.Uuid(), nullable=True),
        sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["matched_invoice_id"], ["gst_invoices.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gst_reconciliation_records")),
    )
    op.create_index("ix_gst_recon_company_date", "gst_reconciliation_records", ["company_id", "document_date"])


def downgrade() -> None:
    op.drop_index("ix_gst_recon_company_date", table_name="gst_reconciliation_records")
    op.drop_table("gst_reconciliation_records")
    op.drop_index(op.f("ix_gst_invoice_lines_invoice_id"), table_name="gst_invoice_lines")
    op.drop_table("gst_invoice_lines")
    op.drop_index("ix_gst_invoices_org_company_date", table_name="gst_invoices")
    op.drop_index(op.f("ix_gst_invoices_company_id"), table_name="gst_invoices")
    op.drop_table("gst_invoices")
    op.drop_table("gst_document_sequences")
    op.drop_index("ix_gst_rules_company_effective", table_name="gst_tax_rules")
    op.drop_index(op.f("ix_gst_tax_rules_company_id"), table_name="gst_tax_rules")
    op.drop_table("gst_tax_rules")
    op.drop_index(op.f("ix_hsn_sac_codes_company_id"), table_name="hsn_sac_codes")
    op.drop_table("hsn_sac_codes")
    op.drop_index("ix_gst_parties_org_company", table_name="gst_parties")
    op.drop_index(op.f("ix_gst_parties_company_id"), table_name="gst_parties")
    op.drop_table("gst_parties")
    op.drop_table("gst_company_settings")
