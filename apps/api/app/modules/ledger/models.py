"""Normalized PostgreSQL models for Double-Entry Vouchers and General Ledger."""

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

from app.core.database import (
    Base,
    MoneyNumeric,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utcnow,
    zero_money,
)


class VoucherNumberingSequence(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-company, per-financial-year, per-voucher-type sequence locked during posting."""

    __tablename__ = "voucher_numbering_sequences"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "financial_year_id",
            "voucher_type",
            name="uq_voucher_seq_company_fy_type",
        ),
        CheckConstraint("next_number >= 1", name="voucher_seq_next_positive"),
        CheckConstraint("padding >= 3 AND padding <= 10", name="voucher_seq_padding_range"),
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
    )
    voucher_type: Mapped[str] = mapped_column(String(20), nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    next_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    padding: Mapped[int] = mapped_column(Integer, default=5, nullable=False)


class Voucher(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Voucher header supporting DRAFT -> VALIDATED -> APPROVED -> POSTED -> REVERSED."""

    __tablename__ = "vouchers"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "financial_year_id",
            "voucher_number",
            name="uq_vouchers_company_fy_number",
        ),
        CheckConstraint(
            "voucher_type IN ("
            "'JOURNAL', 'CONTRA', 'PAYMENT', 'RECEIPT', "
            "'SALES', 'PURCHASE', 'DEBIT_NOTE', 'CREDIT_NOTE'"
            ")",
            name="voucher_valid_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'VALIDATED', 'APPROVED', 'POSTED', 'REVERSED')",
            name="voucher_valid_status",
        ),
        CheckConstraint("total_debit >= 0 AND total_credit >= 0", name="voucher_totals_non_negative"),
        CheckConstraint("exchange_rate > 0", name="voucher_exchange_rate_positive"),
        Index("ix_vouchers_org_company_fy_status", "organization_id", "company_id", "financial_year_id", "status"),
        Index("ix_vouchers_company_posting_date", "company_id", "posting_date"),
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
    financial_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("financial_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    voucher_type: Mapped[str] = mapped_column(String(20), nullable=False)
    voucher_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    voucher_date: Mapped[date] = mapped_column(Date, nullable=False)
    posting_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    exchange_rate: Mapped[Decimal] = mapped_column(
        Numeric(18, 6, asdecimal=True),
        default=Decimal("1.000000"),
        nullable=False,
    )
    reference_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    reference_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    narration: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_debit: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_credit: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    is_balanced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    is_reversal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reversed_voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vouchers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    reversal_voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vouchers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    reversal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    validated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    posted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    lines: Mapped[list["VoucherLine"]] = relationship(
        back_populates="voucher",
        cascade="all, delete-orphan",
        order_by="VoucherLine.line_number.asc()",
    )
    journal_entries: Mapped[list["JournalEntry"]] = relationship(
        back_populates="voucher",
        order_by="JournalEntry.created_at.asc()",
    )


class VoucherLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Single debit OR credit posting line belonging to a voucher."""

    __tablename__ = "voucher_lines"
    __table_args__ = (
        UniqueConstraint("voucher_id", "line_number", name="uq_voucher_lines_voucher_line_num"),
        CheckConstraint("line_number >= 1", name="voucher_line_number_positive"),
        CheckConstraint(
            "debit_amount >= 0 AND credit_amount >= 0",
            name="voucher_line_amounts_non_negative",
        ),
        CheckConstraint(
            "base_debit_amount >= 0 AND base_credit_amount >= 0",
            name="voucher_line_base_amounts_non_negative",
        ),
        CheckConstraint(
            "(debit_amount > 0 AND credit_amount = 0) OR (credit_amount > 0 AND debit_amount = 0)",
            name="voucher_line_exclusive_nonzero_side",
        ),
        CheckConstraint(
            "(base_debit_amount > 0 AND base_credit_amount = 0) OR "
            "(base_credit_amount > 0 AND base_debit_amount = 0)",
            name="voucher_line_exclusive_nonzero_base_side",
        ),
        Index("ix_voucher_lines_company_ledger", "company_id", "ledger_id"),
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
    voucher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vouchers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ledgers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cost_centre_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cost_centres.id", ondelete="RESTRICT"),
        nullable=True,
    )
    debit_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    credit_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    base_debit_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    base_credit_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    line_narration: Mapped[str | None] = mapped_column(String(500), nullable=True)
    party_reference: Mapped[str | None] = mapped_column(String(80), nullable=True)

    voucher: Mapped[Voucher] = relationship(back_populates="lines")


class PostingBatch(Base, UUIDPrimaryKeyMixin):
    """Immutable atomic General Ledger posting batch for a posted voucher."""

    __tablename__ = "posting_batches"
    __table_args__ = (
        CheckConstraint("line_count >= 2", name="posting_batch_min_lines"),
        CheckConstraint(
            "total_debit = total_credit AND total_debit > 0",
            name="posting_batch_tx_balanced",
        ),
        CheckConstraint(
            "base_total_debit = base_total_credit AND base_total_debit > 0",
            name="posting_batch_base_balanced",
        ),
        Index("ix_posting_batches_org_company_fy", "organization_id", "company_id", "financial_year_id"),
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
        ForeignKey("financial_years.id", ondelete="RESTRICT"),
        nullable=False,
    )
    voucher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vouchers.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    batch_number: Mapped[str] = mapped_column(String(64), nullable=False)
    posting_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    total_debit: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    total_credit: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    base_total_debit: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    base_total_credit: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False)
    posted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    posted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )


class JournalEntry(Base, UUIDPrimaryKeyMixin):
    """Immutable General Ledger entry created exclusively during atomic voucher posting."""

    __tablename__ = "journal_entries"
    __table_args__ = (
        CheckConstraint(
            "(debit_amount > 0 AND credit_amount = 0) OR (credit_amount > 0 AND debit_amount = 0)",
            name="journal_entry_exclusive_nonzero_side",
        ),
        CheckConstraint(
            "(base_debit_amount > 0 AND base_credit_amount = 0) OR "
            "(base_credit_amount > 0 AND base_debit_amount = 0)",
            name="journal_entry_exclusive_nonzero_base_side",
        ),
        Index(
            "ix_journal_entries_company_fy_ledger",
            "company_id",
            "financial_year_id",
            "ledger_id",
        ),
        Index("ix_journal_entries_company_date", "company_id", "entry_date"),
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
        ForeignKey("financial_years.id", ondelete="RESTRICT"),
        nullable=False,
    )
    posting_batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("posting_batches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    voucher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vouchers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    voucher_line_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("voucher_lines.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ledgers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cost_centre_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cost_centres.id", ondelete="RESTRICT"),
        nullable=True,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    voucher_type: Mapped[str] = mapped_column(String(20), nullable=False)
    voucher_number: Mapped[str] = mapped_column(String(64), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    debit_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    credit_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    base_debit_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    base_credit_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    is_reversal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )

    voucher: Mapped[Voucher] = relationship(back_populates="journal_entries")


class LedgerIdempotencyRecord(Base, UUIDPrimaryKeyMixin):
    """Prevents duplicate voucher postings or reversals under retries and concurrency."""

    __tablename__ = "ledger_idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "operation",
            "idempotency_key",
            name="uq_idempotency_company_op_key",
        ),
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
    operation: Mapped[str] = mapped_column(String(40), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    voucher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("vouchers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )
