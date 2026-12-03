"""Indian TDS & TCS statutory settings, parties, section rules, deductions, challans & allocations."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0008"
down_revision: str | None = "20261202_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tds_company_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("tan", sa.String(length=10), nullable=True),
        sa.Column("pan", sa.String(length=10), nullable=True),
        sa.Column("deductor_category", sa.String(length=24), nullable=False, server_default=sa.text("'COMPANY'")),
        sa.Column("responsible_person_name", sa.String(length=120), nullable=True),
        sa.Column("responsible_person_designation", sa.String(length=80), nullable=True),
        sa.Column("responsible_person_pan", sa.String(length=10), nullable=True),
        sa.Column("responsible_person_email", sa.String(length=160), nullable=True),
        sa.Column("responsible_person_phone", sa.String(length=20), nullable=True),
        sa.Column("state_code", sa.String(length=2), nullable=True),
        sa.Column("default_tds_payable_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("default_tcs_payable_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("default_interest_late_fee_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False, server_default=sa.text("'UNVERIFIED_USER_CONFIGURED'")),
        sa.Column("verified_by_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "deductor_category IN ('COMPANY', 'PARTNERSHIP_FIRM', 'INDIVIDUAL_HUF', 'GOVERNMENT', 'LOCAL_AUTHORITY', 'AOP_BOI', 'TRUST')",
            name="tds_settings_valid_category",
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["default_interest_late_fee_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["default_tcs_payable_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["default_tds_payable_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", name="uq_tds_settings_company"),
    )

    op.create_table(
        "tds_parties",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("party_role", sa.String(length=12), nullable=False, server_default=sa.text("'DEDUCTEE'")),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("legal_name", sa.String(length=200), nullable=False),
        sa.Column("deductee_type", sa.String(length=24), nullable=False, server_default=sa.text("'COMPANY'")),
        sa.Column("residential_status", sa.String(length=16), nullable=False, server_default=sa.text("'RESIDENT'")),
        sa.Column("pan", sa.String(length=10), nullable=True),
        sa.Column("pan_status", sa.String(length=24), nullable=False, server_default=sa.text("'NO_PAN_OR_INVALID'")),
        sa.Column("pan_aadhaar_linked", sa.Boolean(), nullable=True),
        sa.Column("lower_deduction_cert_no", sa.String(length=64), nullable=True),
        sa.Column("lower_deduction_rate", sa.Numeric(7, 4), nullable=True),
        sa.Column("lower_cert_valid_from", sa.Date(), nullable=True),
        sa.Column("lower_cert_valid_to", sa.Date(), nullable=True),
        sa.Column("lower_cert_limit", sa.Numeric(18, 4), nullable=True),
        sa.Column("email", sa.String(length=160), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("party_role IN ('DEDUCTEE', 'COLLECTEE', 'BOTH')", name="tds_party_valid_role"),
        sa.CheckConstraint(
            "deductee_type IN ('COMPANY', 'INDIVIDUAL_HUF', 'PARTNERSHIP_LLP', 'GOVT_BODY', 'NON_RESIDENT', 'OTHER')",
            name="tds_party_valid_type",
        ),
        sa.CheckConstraint(
            "pan_status IN ('VALID_FORMAT', 'NO_PAN_OR_INVALID', 'INOPERATIVE_PAN', 'USER_VERIFIED')",
            name="tds_party_valid_pan_status",
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ledger_id"], ["ledgers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "code", name="uq_tds_party_company_code"),
        sa.UniqueConstraint("company_id", "ledger_id", name="uq_tds_party_company_ledger"),
    )
    op.create_index("ix_tds_parties_company_id", "tds_parties", ["company_id"])

    op.create_table(
        "tds_section_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("tax_type", sa.String(length=3), nullable=False),
        sa.Column("section_code", sa.String(length=24), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("return_form_type", sa.String(length=12), nullable=False, server_default=sa.text("'26Q'")),
        sa.Column("deductee_type", sa.String(length=24), nullable=False, server_default=sa.text("'ALL'")),
        sa.Column("nature_of_payment", sa.String(length=200), nullable=False),
        sa.Column("base_rate_percent", sa.Numeric(7, 4), nullable=False),
        sa.Column("surcharge_percent", sa.Numeric(7, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("health_education_cess_percent", sa.Numeric(7, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("higher_rate_no_pan_percent", sa.Numeric(7, 4), nullable=True),
        sa.Column("single_txn_threshold", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("cumulative_fy_threshold", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("threshold_mode", sa.String(length=32), nullable=False, server_default=sa.text("'NONE'")),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("liability_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("official_reference", sa.String(length=200), nullable=True),
        sa.Column("verification_status", sa.String(length=24), nullable=False, server_default=sa.text("'PENDING_VERIFICATION'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("tax_type IN ('TDS', 'TCS')", name="tds_rule_valid_tax_type"),
        sa.CheckConstraint("return_form_type IN ('26Q', '27Q', '27EQ', '24Q', 'OTHER')", name="tds_rule_valid_form"),
        sa.CheckConstraint(
            "deductee_type IN ('COMPANY', 'INDIVIDUAL_HUF', 'PARTNERSHIP_LLP', 'GOVT_BODY', 'NON_RESIDENT', 'OTHER', 'ALL')",
            name="tds_rule_valid_deductee_type",
        ),
        sa.CheckConstraint(
            "threshold_mode IN ('NONE', 'SINGLE_OR_CUMULATIVE_WHOLE', 'CUMULATIVE_EXCESS_ONLY')",
            name="tds_rule_valid_thresh_mode",
        ),
        sa.CheckConstraint("base_rate_percent >= 0 AND surcharge_percent >= 0 AND health_education_cess_percent >= 0", name="tds_rule_rates_non_neg"),
        sa.CheckConstraint("single_txn_threshold >= 0 AND cumulative_fy_threshold >= 0", name="tds_rule_thresholds_non_neg"),
        sa.CheckConstraint("verification_status IN ('PENDING_VERIFICATION', 'VERIFIED')", name="tds_rule_valid_verif"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["liability_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "tax_type", "section_code", "version", name="uq_tds_rule_company_sec_ver"),
    )
    op.create_index("ix_tds_rule_lookup", "tds_section_rules", ["company_id", "tax_type", "section_code", "effective_from"])

    op.create_table(
        "tds_document_sequences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("doc_type", sa.String(length=24), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("next_number", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("padding", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("next_number >= 1", name="tds_seq_next_positive"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "financial_year_id", "doc_type", name="uq_tds_seq_company_fy_type"),
    )

    op.create_table(
        "tds_transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("deduction_number", sa.String(length=48), nullable=False),
        sa.Column("tax_type", sa.String(length=3), nullable=False),
        sa.Column("section_rule_id", sa.Uuid(), nullable=False),
        sa.Column("section_code", sa.String(length=24), nullable=False),
        sa.Column("return_form_type", sa.String(length=12), nullable=False),
        sa.Column("party_id", sa.Uuid(), nullable=False),
        sa.Column("txn_date", sa.Date(), nullable=False),
        sa.Column("quarter", sa.String(length=2), nullable=False),
        sa.Column("gross_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("ytd_prior_gross", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("taxable_base_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("applied_rate_percent", sa.Numeric(7, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("base_tax_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("surcharge_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("cess_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("total_tax", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("net_party_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("deposited_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("posting_mode", sa.String(length=24), nullable=False, server_default=sa.text("'RECLASSIFY_FROM_PARTY'")),
        sa.Column("expense_or_income_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("liability_ledger_id", sa.Uuid(), nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=True),
        sa.Column("source_gst_invoice_id", sa.Uuid(), nullable=True),
        sa.Column("applied_exception_type", sa.String(length=32), nullable=False, server_default=sa.text("'STANDARD_RATE'")),
        sa.Column("exception_notes", sa.String(length=300), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'DEDUCTED'")),
        sa.Column("reference_number", sa.String(length=64), nullable=True),
        sa.Column("narration", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("tax_type IN ('TDS', 'TCS')", name="tds_txn_valid_tax_type"),
        sa.CheckConstraint("quarter IN ('Q1', 'Q2', 'Q3', 'Q4')", name="tds_txn_valid_quarter"),
        sa.CheckConstraint("posting_mode IN ('DEDUCT_WITH_EXPENSE', 'RECLASSIFY_FROM_PARTY', 'WITHHOLDING_ONLY')", name="tds_txn_valid_post_mode"),
        sa.CheckConstraint("status IN ('DEDUCTED', 'CHALLAN_ALLOCATED', 'DEPOSITED', 'REVERSED')", name="tds_txn_valid_status"),
        sa.CheckConstraint("gross_amount > 0 AND total_tax >= 0 AND deposited_amount >= 0", name="tds_txn_amounts_valid"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["expense_or_income_ledger_id"], ["ledgers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["liability_ledger_id"], ["ledgers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["party_id"], ["tds_parties.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["section_rule_id"], ["tds_section_rules.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_gst_invoice_id"], ["gst_invoices.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tds_txn_company_fy_q", "tds_transactions", ["company_id", "financial_year_id", "quarter"])

    op.create_table(
        "tds_challans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("challan_number", sa.String(length=48), nullable=False),
        sa.Column("tax_type", sa.String(length=3), nullable=False),
        sa.Column("section_code", sa.String(length=24), nullable=False),
        sa.Column("quarter", sa.String(length=2), nullable=False),
        sa.Column("bsr_code", sa.String(length=7), nullable=False),
        sa.Column("challan_serial_no", sa.String(length=16), nullable=False),
        sa.Column("deposit_date", sa.Date(), nullable=False),
        sa.Column("minor_head_code", sa.String(length=12), nullable=False, server_default=sa.text("'200'")),
        sa.Column("bank_ledger_id", sa.Uuid(), nullable=False),
        sa.Column("liability_ledger_id", sa.Uuid(), nullable=False),
        sa.Column("tax_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("interest_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("late_fee_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("penalty_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("total_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("status", sa.String(length=12), nullable=False, server_default=sa.text("'DRAFT'")),
        sa.Column("voucher_id", sa.Uuid(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("tax_type IN ('TDS', 'TCS')", name="tds_challan_valid_tax_type"),
        sa.CheckConstraint("quarter IN ('Q1', 'Q2', 'Q3', 'Q4')", name="tds_challan_valid_quarter"),
        sa.CheckConstraint("status IN ('DRAFT', 'PAID')", name="tds_challan_valid_status"),
        sa.CheckConstraint("tax_amount >= 0 AND interest_amount >= 0 AND late_fee_amount >= 0 AND penalty_amount >= 0 AND total_amount > 0", name="tds_challan_amounts_valid"),
        sa.ForeignKeyConstraint(["bank_ledger_id"], ["ledgers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["liability_ledger_id"], ["ledgers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tds_challans_company_id", "tds_challans", ["company_id"])

    op.create_table(
        "tds_challan_allocations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("challan_id", sa.Uuid(), nullable=False),
        sa.Column("tds_transaction_id", sa.Uuid(), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("allocated_amount > 0", name="tds_alloc_positive"),
        sa.ForeignKeyConstraint(["challan_id"], ["tds_challans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tds_transaction_id"], ["tds_transactions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("challan_id", "tds_transaction_id", name="uq_tds_challan_alloc_pair"),
    )
    op.create_index("ix_tds_challan_allocations_challan_id", "tds_challan_allocations", ["challan_id"])
    op.create_index("ix_tds_challan_allocations_tds_transaction_id", "tds_challan_allocations", ["tds_transaction_id"])


def downgrade() -> None:
    op.drop_index("ix_tds_challan_allocations_tds_transaction_id", table_name="tds_challan_allocations")
    op.drop_index("ix_tds_challan_allocations_challan_id", table_name="tds_challan_allocations")
    op.drop_table("tds_challan_allocations")
    op.drop_index("ix_tds_challans_company_id", table_name="tds_challans")
    op.drop_table("tds_challans")
    op.drop_index("ix_tds_txn_company_fy_q", table_name="tds_transactions")
    op.drop_table("tds_transactions")
    op.drop_table("tds_document_sequences")
    op.drop_index("ix_tds_rule_lookup", table_name="tds_section_rules")
    op.drop_table("tds_section_rules")
    op.drop_index("ix_tds_parties_company_id", table_name="tds_parties")
    op.drop_table("tds_parties")
    op.drop_table("tds_company_settings")
