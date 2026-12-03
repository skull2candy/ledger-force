"""General ledger engine: voucher numbering, vouchers, lines, posting batches, journal entries, idempotency."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0003"
down_revision: str | None = "20261202_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "voucher_numbering_sequences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("voucher_type", sa.String(length=20), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("next_number", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("padding", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("next_number >= 1", name=op.f("ck_voucher_numbering_sequences_voucher_seq_next_positive")),
        sa.CheckConstraint(
            "padding >= 3 AND padding <= 10",
            name=op.f("ck_voucher_numbering_sequences_voucher_seq_padding_range"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_voucher_numbering_sequences_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["financial_year_id"],
            ["financial_years.id"],
            name=op.f("fk_voucher_numbering_sequences_financial_year_id_financial_years"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_voucher_numbering_sequences_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_voucher_numbering_sequences")),
        sa.UniqueConstraint(
            "company_id",
            "financial_year_id",
            "voucher_type",
            name="uq_voucher_seq_company_fy_type",
        ),
    )

    op.create_table(
        "vouchers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("voucher_type", sa.String(length=20), nullable=False),
        sa.Column("voucher_number", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'DRAFT'")),
        sa.Column("voucher_date", sa.Date(), nullable=False),
        sa.Column("posting_date", sa.Date(), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("exchange_rate", sa.Numeric(precision=18, scale=6), nullable=False, server_default=sa.text("1.000000")),
        sa.Column("reference_number", sa.String(length=80), nullable=True),
        sa.Column("reference_date", sa.Date(), nullable=True),
        sa.Column("narration", sa.Text(), nullable=True),
        sa.Column("total_debit", sa.Numeric(precision=18, scale=4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("total_credit", sa.Numeric(precision=18, scale=4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("is_balanced", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_reversal", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reversed_voucher_id", sa.Uuid(), nullable=True),
        sa.Column("reversal_voucher_id", sa.Uuid(), nullable=True),
        sa.Column("reversal_reason", sa.Text(), nullable=True),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("validated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("posted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reversed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "voucher_type IN ('JOURNAL', 'CONTRA', 'PAYMENT', 'RECEIPT', "
            "'SALES', 'PURCHASE', 'DEBIT_NOTE', 'CREDIT_NOTE')",
            name=op.f("ck_vouchers_voucher_valid_type"),
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'VALIDATED', 'APPROVED', 'POSTED', 'REVERSED')",
            name=op.f("ck_vouchers_voucher_valid_status"),
        ),
        sa.CheckConstraint(
            "total_debit >= 0 AND total_credit >= 0",
            name=op.f("ck_vouchers_voucher_totals_non_negative"),
        ),
        sa.CheckConstraint("exchange_rate > 0", name=op.f("ck_vouchers_voucher_exchange_rate_positive")),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], name=op.f("fk_vouchers_approved_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_vouchers_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_vouchers_created_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], name=op.f("fk_vouchers_financial_year_id_financial_years"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_vouchers_organization_id_organizations"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["posted_by_user_id"], ["users.id"], name=op.f("fk_vouchers_posted_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reversal_voucher_id"], ["vouchers.id"], name=op.f("fk_vouchers_reversal_voucher_id_vouchers"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reversed_by_user_id"], ["users.id"], name=op.f("fk_vouchers_reversed_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reversed_voucher_id"], ["vouchers.id"], name=op.f("fk_vouchers_reversed_voucher_id_vouchers"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["validated_by_user_id"], ["users.id"], name=op.f("fk_vouchers_validated_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vouchers")),
        sa.UniqueConstraint("company_id", "financial_year_id", "voucher_number", name="uq_vouchers_company_fy_number"),
    )
    op.create_index(op.f("ix_vouchers_company_id"), "vouchers", ["company_id"])
    op.create_index(op.f("ix_vouchers_financial_year_id"), "vouchers", ["financial_year_id"])
    op.create_index("ix_vouchers_org_company_fy_status", "vouchers", ["organization_id", "company_id", "financial_year_id", "status"])
    op.create_index("ix_vouchers_company_posting_date", "vouchers", ["company_id", "posting_date"])

    op.create_table(
        "voucher_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("cost_centre_id", sa.Uuid(), nullable=True),
        sa.Column("debit_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("credit_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("base_debit_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("base_credit_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("line_narration", sa.String(length=500), nullable=True),
        sa.Column("party_reference", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("line_number >= 1", name=op.f("ck_voucher_lines_voucher_line_number_positive")),
        sa.CheckConstraint("debit_amount >= 0 AND credit_amount >= 0", name=op.f("ck_voucher_lines_voucher_line_amounts_non_negative")),
        sa.CheckConstraint("base_debit_amount >= 0 AND base_credit_amount >= 0", name=op.f("ck_voucher_lines_voucher_line_base_amounts_non_negative")),
        sa.CheckConstraint(
            "(debit_amount > 0 AND credit_amount = 0) OR (credit_amount > 0 AND debit_amount = 0)",
            name=op.f("ck_voucher_lines_voucher_line_exclusive_nonzero_side"),
        ),
        sa.CheckConstraint(
            "(base_debit_amount > 0 AND base_credit_amount = 0) OR (base_credit_amount > 0 AND base_debit_amount = 0)",
            name=op.f("ck_voucher_lines_voucher_line_exclusive_nonzero_base_side"),
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_voucher_lines_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["cost_centre_id"], ["cost_centres.id"], name=op.f("fk_voucher_lines_cost_centre_id_cost_centres"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ledger_id"], ["ledgers.id"], name=op.f("fk_voucher_lines_ledger_id_ledgers"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_voucher_lines_organization_id_organizations"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], name=op.f("fk_voucher_lines_voucher_id_vouchers"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_voucher_lines")),
        sa.UniqueConstraint("voucher_id", "line_number", name="uq_voucher_lines_voucher_line_num"),
    )
    op.create_index(op.f("ix_voucher_lines_voucher_id"), "voucher_lines", ["voucher_id"])
    op.create_index(op.f("ix_voucher_lines_ledger_id"), "voucher_lines", ["ledger_id"])
    op.create_index("ix_voucher_lines_company_ledger", "voucher_lines", ["company_id", "ledger_id"])

    op.create_table(
        "posting_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=False),
        sa.Column("batch_number", sa.String(length=64), nullable=False),
        sa.Column("posting_date", sa.Date(), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("total_debit", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("total_credit", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("base_total_debit", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("base_total_credit", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("line_count", sa.Integer(), nullable=False),
        sa.Column("posted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("line_count >= 2", name=op.f("ck_posting_batches_posting_batch_min_lines")),
        sa.CheckConstraint("total_debit = total_credit AND total_debit > 0", name=op.f("ck_posting_batches_posting_batch_tx_balanced")),
        sa.CheckConstraint("base_total_debit = base_total_credit AND base_total_debit > 0", name=op.f("ck_posting_batches_posting_batch_base_balanced")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_posting_batches_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], name=op.f("fk_posting_batches_financial_year_id_financial_years"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_posting_batches_organization_id_organizations"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["posted_by_user_id"], ["users.id"], name=op.f("fk_posting_batches_posted_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], name=op.f("fk_posting_batches_voucher_id_vouchers"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_posting_batches")),
        sa.UniqueConstraint("voucher_id", name=op.f("uq_posting_batches_voucher_id")),
    )
    op.create_index("ix_posting_batches_org_company_fy", "posting_batches", ["organization_id", "company_id", "financial_year_id"])

    op.create_table(
        "journal_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(), nullable=False),
        sa.Column("posting_batch_id", sa.Uuid(), nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=False),
        sa.Column("voucher_line_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("cost_centre_id", sa.Uuid(), nullable=True),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("voucher_type", sa.String(length=20), nullable=False),
        sa.Column("voucher_number", sa.String(length=64), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("debit_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("credit_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("base_debit_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("base_credit_amount", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("is_reversal", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(debit_amount > 0 AND credit_amount = 0) OR (credit_amount > 0 AND debit_amount = 0)",
            name=op.f("ck_journal_entries_journal_entry_exclusive_nonzero_side"),
        ),
        sa.CheckConstraint(
            "(base_debit_amount > 0 AND base_credit_amount = 0) OR (base_credit_amount > 0 AND base_debit_amount = 0)",
            name=op.f("ck_journal_entries_journal_entry_exclusive_nonzero_base_side"),
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_journal_entries_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["cost_centre_id"], ["cost_centres.id"], name=op.f("fk_journal_entries_cost_centre_id_cost_centres"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["financial_year_id"], ["financial_years.id"], name=op.f("fk_journal_entries_financial_year_id_financial_years"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ledger_id"], ["ledgers.id"], name=op.f("fk_journal_entries_ledger_id_ledgers"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_journal_entries_organization_id_organizations"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["posting_batch_id"], ["posting_batches.id"], name=op.f("fk_journal_entries_posting_batch_id_posting_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], name=op.f("fk_journal_entries_voucher_id_vouchers"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["voucher_line_id"], ["voucher_lines.id"], name=op.f("fk_journal_entries_voucher_line_id_voucher_lines"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_journal_entries")),
    )
    op.create_index(op.f("ix_journal_entries_posting_batch_id"), "journal_entries", ["posting_batch_id"])
    op.create_index(op.f("ix_journal_entries_voucher_id"), "journal_entries", ["voucher_id"])
    op.create_index(op.f("ix_journal_entries_ledger_id"), "journal_entries", ["ledger_id"])
    op.create_index("ix_journal_entries_company_fy_ledger", "journal_entries", ["company_id", "financial_year_id", "ledger_id"])
    op.create_index("ix_journal_entries_company_date", "journal_entries", ["company_id", "entry_date"])

    op.create_table(
        "ledger_idempotency_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_ledger_idempotency_records_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_ledger_idempotency_records_created_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_ledger_idempotency_records_organization_id_organizations"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], name=op.f("fk_ledger_idempotency_records_voucher_id_vouchers"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ledger_idempotency_records")),
        sa.UniqueConstraint("company_id", "operation", "idempotency_key", name="uq_idempotency_company_op_key"),
    )


def downgrade() -> None:
    op.drop_table("ledger_idempotency_records")

    op.drop_index("ix_journal_entries_company_date", table_name="journal_entries")
    op.drop_index("ix_journal_entries_company_fy_ledger", table_name="journal_entries")
    op.drop_index(op.f("ix_journal_entries_ledger_id"), table_name="journal_entries")
    op.drop_index(op.f("ix_journal_entries_voucher_id"), table_name="journal_entries")
    op.drop_index(op.f("ix_journal_entries_posting_batch_id"), table_name="journal_entries")
    op.drop_table("journal_entries")

    op.drop_index("ix_posting_batches_org_company_fy", table_name="posting_batches")
    op.drop_table("posting_batches")

    op.drop_index("ix_voucher_lines_company_ledger", table_name="voucher_lines")
    op.drop_index(op.f("ix_voucher_lines_ledger_id"), table_name="voucher_lines")
    op.drop_index(op.f("ix_voucher_lines_voucher_id"), table_name="voucher_lines")
    op.drop_table("voucher_lines")

    op.drop_index("ix_vouchers_company_posting_date", table_name="vouchers")
    op.drop_index("ix_vouchers_org_company_fy_status", table_name="vouchers")
    op.drop_index(op.f("ix_vouchers_financial_year_id"), table_name="vouchers")
    op.drop_index(op.f("ix_vouchers_company_id"), table_name="vouchers")
    op.drop_table("vouchers")

    op.drop_table("voucher_numbering_sequences")
