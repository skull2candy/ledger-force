"""Banking accounts, encrypted numbers, cheque tracking, statement imports, and BRS tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0007"
down_revision: str | None = "20261202_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "bank_import_mappings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("mapping_name", sa.String(length=80), nullable=False),
        sa.Column("file_format", sa.String(length=8), nullable=False, server_default=sa.text("'CSV'")),
        sa.Column("header_row_index", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("date_column", sa.String(length=80), nullable=False),
        sa.Column("date_format", sa.String(length=32), nullable=False, server_default=sa.text("'%Y-%m-%d'")),
        sa.Column("description_column", sa.String(length=80), nullable=False),
        sa.Column("reference_column", sa.String(length=80), nullable=True),
        sa.Column("debit_column", sa.String(length=80), nullable=True),
        sa.Column("credit_column", sa.String(length=80), nullable=True),
        sa.Column("amount_column", sa.String(length=80), nullable=True),
        sa.Column("dr_cr_column", sa.String(length=80), nullable=True),
        sa.Column("balance_column", sa.String(length=80), nullable=True),
        sa.Column("value_date_column", sa.String(length=80), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("file_format IN ('CSV', 'TSV', 'XLSX')", name="bank_map_valid_format"),
        sa.CheckConstraint("header_row_index >= 1", name="bank_map_header_row_pos"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "mapping_name", name="uq_bank_import_map_name"),
    )
    op.create_index("ix_bank_import_mappings_company_id", "bank_import_mappings", ["company_id"])

    op.create_table(
        "bank_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("account_name", sa.String(length=120), nullable=False),
        sa.Column("bank_name", sa.String(length=120), nullable=False),
        sa.Column("branch_name", sa.String(length=120), nullable=True),
        sa.Column("account_type", sa.String(length=16), nullable=False, server_default=sa.text("'CURRENT'")),
        sa.Column("account_number_encrypted", sa.Text(), nullable=False),
        sa.Column("account_number_masked", sa.String(length=32), nullable=False),
        sa.Column("account_number_hash", sa.String(length=64), nullable=False),
        sa.Column("ifsc_code", sa.String(length=11), nullable=True),
        sa.Column("swift_code", sa.String(length=11), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("overdraft_limit", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("default_import_mapping_id", sa.Uuid(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("account_type IN ('CURRENT', 'SAVINGS', 'OD_CC', 'ESCROW')", name="bank_valid_acct_type"),
        sa.CheckConstraint("overdraft_limit >= 0", name="bank_od_limit_non_neg"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["default_import_mapping_id"], ["bank_import_mappings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ledger_id"], ["ledgers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "account_number_hash", name="uq_bank_account_company_hash"),
    )
    op.create_index("ix_bank_accounts_company_id", "bank_accounts", ["company_id"])

    op.create_table(
        "cheque_books",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("bank_account_id", sa.Uuid(), nullable=False),
        sa.Column("book_name", sa.String(length=80), nullable=False),
        sa.Column("series_prefix", sa.String(length=16), nullable=False, server_default=sa.text("''")),
        sa.Column("start_number", sa.Integer(), nullable=False),
        sa.Column("end_number", sa.Integer(), nullable=False),
        sa.Column("next_number", sa.Integer(), nullable=False),
        sa.Column("padding", sa.Integer(), nullable=False, server_default=sa.text("6")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("start_number >= 1 AND end_number >= start_number", name="cheque_book_valid_range"),
        sa.CheckConstraint("padding >= 4 AND padding <= 10", name="cheque_book_valid_padding"),
        sa.ForeignKeyConstraint(["bank_account_id"], ["bank_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cheque_books_bank_account_id", "cheque_books", ["bank_account_id"])

    op.create_table(
        "cheque_leaves",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("bank_account_id", sa.Uuid(), nullable=False),
        sa.Column("cheque_book_id", sa.Uuid(), nullable=False),
        sa.Column("cheque_number", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'AVAILABLE'")),
        sa.Column("voucher_id", sa.Uuid(), nullable=True),
        sa.Column("payee_name", sa.String(length=160), nullable=True),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("amount", sa.Numeric(18, 4), nullable=True),
        sa.Column("clearing_date", sa.Date(), nullable=True),
        sa.Column("remarks", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('AVAILABLE', 'ISSUED', 'CLEARED', 'BOUNCED', 'CANCELLED', 'VOID')",
            name="cheque_leaf_valid_status",
        ),
        sa.ForeignKeyConstraint(["bank_account_id"], ["bank_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["cheque_book_id"], ["cheque_books.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bank_account_id", "cheque_number", name="uq_cheque_leaf_acct_num"),
    )
    op.create_index("ix_cheque_leaves_bank_account_id", "cheque_leaves", ["bank_account_id"])

    op.create_table(
        "bank_payment_instruments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("bank_account_id", sa.Uuid(), nullable=False),
        sa.Column("voucher_id", sa.Uuid(), nullable=False),
        sa.Column("journal_entry_id", sa.Uuid(), nullable=True),
        sa.Column("payment_mode", sa.String(length=20), nullable=False),
        sa.Column("instrument_number", sa.String(length=64), nullable=True),
        sa.Column("instrument_date", sa.Date(), nullable=True),
        sa.Column("utr_reference", sa.String(length=64), nullable=True),
        sa.Column("counterparty_name", sa.String(length=160), nullable=True),
        sa.Column("cheque_leaf_id", sa.Uuid(), nullable=True),
        sa.Column("clearance_status", sa.String(length=16), nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column("cleared_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "payment_mode IN ('CHEQUE', 'NEFT', 'RTGS', 'IMPS', 'UPI', 'ACH', 'CARD', 'CASH', 'BANK_CHARGES', 'INTEREST', 'OTHER')",
            name="bank_instr_valid_mode",
        ),
        sa.CheckConstraint(
            "clearance_status IN ('PENDING', 'CLEARED', 'BOUNCED', 'CANCELLED')",
            name="bank_instr_valid_status",
        ),
        sa.ForeignKeyConstraint(["bank_account_id"], ["bank_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["cheque_leaf_id"], ["cheque_leaves.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["journal_entry_id"], ["journal_entries.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["voucher_id"], ["vouchers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_bank_payment_instruments_bank_account_id", "bank_payment_instruments", ["bank_account_id"])
    op.create_index("ix_bank_payment_instruments_journal_entry_id", "bank_payment_instruments", ["journal_entry_id"])

    op.create_table(
        "bank_statement_imports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("bank_account_id", sa.Uuid(), nullable=False),
        sa.Column("mapping_id", sa.Uuid(), nullable=True),
        sa.Column("file_name", sa.String(length=200), nullable=False),
        sa.Column("file_format", sa.String(length=8), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("imported_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("statement_closing_balance", sa.Numeric(18, 4), nullable=True),
        sa.Column("imported_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["bank_account_id"], ["bank_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["imported_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["mapping_id"], ["bank_import_mappings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_bank_statement_imports_bank_account_id", "bank_statement_imports", ["bank_account_id"])

    op.create_table(
        "bank_statement_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("import_id", sa.Uuid(), nullable=False),
        sa.Column("bank_account_id", sa.Uuid(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("txn_date", sa.Date(), nullable=False),
        sa.Column("value_date", sa.Date(), nullable=True),
        sa.Column("direction", sa.String(length=2), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("balance_after", sa.Numeric(18, 4), nullable=True),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("reference_number", sa.String(length=120), nullable=True),
        sa.Column("fingerprint_hash", sa.String(length=64), nullable=False),
        sa.Column("is_duplicate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reconciled_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("match_status", sa.String(length=24), nullable=False, server_default=sa.text("'UNMATCHED'")),
        sa.Column("exception_reason", sa.String(length=300), nullable=True),
        sa.Column("variance_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reconciled_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("direction IN ('CR', 'DR')", name="bank_stmt_valid_dir"),
        sa.CheckConstraint("amount > 0", name="bank_stmt_amount_positive"),
        sa.CheckConstraint("reconciled_amount >= 0 AND reconciled_amount <= amount", name="bank_stmt_rec_amt_range"),
        sa.CheckConstraint(
            "match_status IN ('UNMATCHED', 'PARTIALLY_MATCHED', 'MATCHED', 'EXCEPTION', 'DUPLICATE_SKIPPED')",
            name="bank_stmt_valid_status",
        ),
        sa.ForeignKeyConstraint(["bank_account_id"], ["bank_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["import_id"], ["bank_statement_imports.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reconciled_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_bank_stmt_acct_date", "bank_statement_lines", ["bank_account_id", "txn_date"])
    op.create_index("ix_bank_stmt_fingerprint", "bank_statement_lines", ["bank_account_id", "fingerprint_hash"])
    op.create_index("ix_bank_statement_lines_import_id", "bank_statement_lines", ["import_id"])

    op.create_table(
        "bank_reconciliation_matches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("statement_line_id", sa.Uuid(), nullable=False),
        sa.Column("journal_entry_id", sa.Uuid(), nullable=False),
        sa.Column("matched_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("match_kind", sa.String(length=32), nullable=False, server_default=sa.text("'MANUAL'")),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("matched_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("matched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("unmatched_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("unmatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("unmatch_reason", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("matched_amount > 0", name="bank_match_amt_positive"),
        sa.CheckConstraint(
            "match_kind IN ('MANUAL', 'SUGGESTED_ACCEPTED', 'PARTIAL', 'EXPLICIT_AUTHORIZED_POST')",
            name="bank_match_valid_kind",
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["journal_entry_id"], ["journal_entries.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["matched_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["statement_line_id"], ["bank_statement_lines.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unmatched_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_bank_match_je", "bank_reconciliation_matches", ["journal_entry_id", "is_active"])
    op.create_index("ix_bank_reconciliation_matches_statement_line_id", "bank_reconciliation_matches", ["statement_line_id"])


def downgrade() -> None:
    op.drop_index("ix_bank_reconciliation_matches_statement_line_id", table_name="bank_reconciliation_matches")
    op.drop_index("ix_bank_match_je", table_name="bank_reconciliation_matches")
    op.drop_table("bank_reconciliation_matches")
    op.drop_index("ix_bank_statement_lines_import_id", table_name="bank_statement_lines")
    op.drop_index("ix_bank_stmt_fingerprint", table_name="bank_statement_lines")
    op.drop_index("ix_bank_stmt_acct_date", table_name="bank_statement_lines")
    op.drop_table("bank_statement_lines")
    op.drop_index("ix_bank_statement_imports_bank_account_id", table_name="bank_statement_imports")
    op.drop_table("bank_statement_imports")
    op.drop_index("ix_bank_payment_instruments_journal_entry_id", table_name="bank_payment_instruments")
    op.drop_index("ix_bank_payment_instruments_bank_account_id", table_name="bank_payment_instruments")
    op.drop_table("bank_payment_instruments")
    op.drop_index("ix_cheque_leaves_bank_account_id", table_name="cheque_leaves")
    op.drop_table("cheque_leaves")
    op.drop_index("ix_cheque_books_bank_account_id", table_name="cheque_books")
    op.drop_table("cheque_books")
    op.drop_index("ix_bank_accounts_company_id", table_name="bank_accounts")
    op.drop_table("bank_accounts")
    op.drop_index("ix_bank_import_mappings_company_id", table_name="bank_import_mappings")
    op.drop_table("bank_import_mappings")
