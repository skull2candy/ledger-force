"""Normalized PostgreSQL models for Bank Accounts, Cheques, Statements & Reconciliation."""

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
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import (
    Base,
    MoneyNumeric,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utcnow,
    zero_money,
)


class BankImportMapping(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Configurable column mapping template for CSV/TSV/XLSX bank statement imports."""

    __tablename__ = "bank_import_mappings"
    __table_args__ = (
        UniqueConstraint("company_id", "mapping_name", name="uq_bank_import_map_name"),
        CheckConstraint("file_format IN ('CSV', 'TSV', 'XLSX')", name="bank_map_valid_format"),
        CheckConstraint("header_row_index >= 1", name="bank_map_header_row_pos"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mapping_name: Mapped[str] = mapped_column(String(80), nullable=False)
    file_format: Mapped[str] = mapped_column(String(8), nullable=False, default="CSV")
    header_row_index: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    date_column: Mapped[str] = mapped_column(String(80), nullable=False)
    date_format: Mapped[str] = mapped_column(String(32), nullable=False, default="%Y-%m-%d")
    description_column: Mapped[str] = mapped_column(String(80), nullable=False)
    reference_column: Mapped[str | None] = mapped_column(String(80), nullable=True)
    debit_column: Mapped[str | None] = mapped_column(String(80), nullable=True)
    credit_column: Mapped[str | None] = mapped_column(String(80), nullable=True)
    amount_column: Mapped[str | None] = mapped_column(String(80), nullable=True)
    dr_cr_column: Mapped[str | None] = mapped_column(String(80), nullable=True)
    balance_column: Mapped[str | None] = mapped_column(String(80), nullable=True)
    value_date_column: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class BankAccount(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Company bank account linked to a Bank GL Ledger with encrypted account number at rest."""

    __tablename__ = "bank_accounts"
    __table_args__ = (
        UniqueConstraint("company_id", "account_number_hash", name="uq_bank_account_company_hash"),
        CheckConstraint("account_type IN ('CURRENT', 'SAVINGS', 'OD_CC', 'ESCROW')", name="bank_valid_acct_type"),
        CheckConstraint("overdraft_limit >= 0", name="bank_od_limit_non_neg"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )
    account_name: Mapped[str] = mapped_column(String(120), nullable=False)
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False)
    branch_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    account_type: Mapped[str] = mapped_column(String(16), nullable=False, default="CURRENT")

    account_number_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    account_number_masked: Mapped[str] = mapped_column(String(32), nullable=False)
    account_number_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ifsc_code: Mapped[str | None] = mapped_column(String(11), nullable=True)
    swift_code: Mapped[str | None] = mapped_column(String(11), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    overdraft_limit: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    default_import_mapping_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bank_import_mappings.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    ledger = relationship("Ledger", foreign_keys=[ledger_id])


class ChequeBook(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Cheque book range registered for a BankAccount."""

    __tablename__ = "cheque_books"
    __table_args__ = (
        CheckConstraint("start_number >= 1 AND end_number >= start_number", name="cheque_book_valid_range"),
        CheckConstraint("padding >= 4 AND padding <= 10", name="cheque_book_valid_padding"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    bank_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_name: Mapped[str] = mapped_column(String(80), nullable=False)
    series_prefix: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    start_number: Mapped[int] = mapped_column(Integer, nullable=False)
    end_number: Mapped[int] = mapped_column(Integer, nullable=False)
    next_number: Mapped[int] = mapped_column(Integer, nullable=False)
    padding: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ChequeLeaf(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Individual cheque leaf lifecycle tracking."""

    __tablename__ = "cheque_leaves"
    __table_args__ = (
        UniqueConstraint("bank_account_id", "cheque_number", name="uq_cheque_leaf_acct_num"),
        CheckConstraint(
            "status IN ('AVAILABLE', 'ISSUED', 'CLEARED', 'BOUNCED', 'CANCELLED', 'VOID')",
            name="cheque_leaf_valid_status",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    bank_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cheque_book_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cheque_books.id", ondelete="CASCADE"), nullable=False
    )
    cheque_number: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="AVAILABLE")
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    payee_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(MoneyNumeric, nullable=True)
    clearing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    remarks: Mapped[str | None] = mapped_column(String(255), nullable=True)


class BankPaymentInstrument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tracks payment mode, UTR/NEFT/RTGS/UPI/Cheque reference, and clearance status for bank journal entries."""

    __tablename__ = "bank_payment_instruments"
    __table_args__ = (
        CheckConstraint(
            "payment_mode IN ('CHEQUE', 'NEFT', 'RTGS', 'IMPS', 'UPI', 'ACH', 'CARD', 'CASH', 'BANK_CHARGES', 'INTEREST', 'OTHER')",
            name="bank_instr_valid_mode",
        ),
        CheckConstraint(
            "clearance_status IN ('PENDING', 'CLEARED', 'BOUNCED', 'CANCELLED')",
            name="bank_instr_valid_status",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    bank_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    voucher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="CASCADE"), nullable=False
    )
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("journal_entries.id", ondelete="SET NULL"), nullable=True, index=True
    )
    payment_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    instrument_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    instrument_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    utr_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    counterparty_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    cheque_leaf_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cheque_leaves.id", ondelete="SET NULL"), nullable=True
    )
    clearance_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    cleared_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class BankStatementImport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Audit batch record for an uploaded bank statement file."""

    __tablename__ = "bank_statement_imports"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    bank_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mapping_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bank_import_mappings.id", ondelete="SET NULL"), nullable=True
    )
    file_name: Mapped[str] = mapped_column(String(200), nullable=False)
    file_format: Mapped[str] = mapped_column(String(8), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    statement_closing_balance: Mapped[Decimal | None] = mapped_column(MoneyNumeric, nullable=True)
    imported_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    lines: Mapped[list["BankStatementLine"]] = relationship(
        back_populates="statement_import", cascade="all, delete-orphan", order_by="BankStatementLine.row_number"
    )


class BankStatementLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Normalized bank statement transaction line with duplicate fingerprint & reconciliation status."""

    __tablename__ = "bank_statement_lines"
    __table_args__ = (
        CheckConstraint("direction IN ('CR', 'DR')", name="bank_stmt_valid_dir"),
        CheckConstraint("amount > 0", name="bank_stmt_amount_positive"),
        CheckConstraint("reconciled_amount >= 0 AND reconciled_amount <= amount", name="bank_stmt_rec_amt_range"),
        CheckConstraint(
            "match_status IN ('UNMATCHED', 'PARTIALLY_MATCHED', 'MATCHED', 'EXCEPTION', 'DUPLICATE_SKIPPED')",
            name="bank_stmt_valid_status",
        ),
        Index("ix_bank_stmt_acct_date", "bank_account_id", "txn_date"),
        Index("ix_bank_stmt_fingerprint", "bank_account_id", "fingerprint_hash"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    import_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bank_statement_imports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bank_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    txn_date: Mapped[date] = mapped_column(Date, nullable=False)
    value_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    direction: Mapped[str] = mapped_column(String(2), nullable=False)  # CR (deposit) or DR (withdrawal)
    amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    balance_after: Mapped[Decimal | None] = mapped_column(MoneyNumeric, nullable=True)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    fingerprint_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    reconciled_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    match_status: Mapped[str] = mapped_column(String(24), nullable=False, default="UNMATCHED")
    exception_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    variance_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reconciled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    statement_import: Mapped[BankStatementImport] = relationship(back_populates="lines")
    matches: Mapped[list["BankReconciliationMatch"]] = relationship(
        back_populates="statement_line", cascade="all, delete-orphan"
    )


class BankReconciliationMatch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Many-to-many weighted reconciliation link between BankStatementLine and JournalEntry (supports 1:1, many:1, and partial)."""

    __tablename__ = "bank_reconciliation_matches"
    __table_args__ = (
        CheckConstraint("matched_amount > 0", name="bank_match_amt_positive"),
        CheckConstraint(
            "match_kind IN ('MANUAL', 'SUGGESTED_ACCEPTED', 'PARTIAL', 'EXPLICIT_AUTHORIZED_POST')",
            name="bank_match_valid_kind",
        ),
        Index("ix_bank_match_je", "journal_entry_id", "is_active"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    statement_line_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bank_statement_lines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    journal_entry_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("journal_entries.id", ondelete="RESTRICT"), nullable=False
    )
    matched_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    match_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="MANUAL")
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    matched_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    matched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    unmatched_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    unmatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    unmatch_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    statement_line: Mapped[BankStatementLine] = relationship(back_populates="matches")
