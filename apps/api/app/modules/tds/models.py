"""Normalized PostgreSQL models for Indian TDS and TCS accounting, rules, challans & allocations."""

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
    zero_money,
)


class TdsCompanySettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Deductor / Collector statutory profile, TAN/PAN, and default liability GL ledgers."""

    __tablename__ = "tds_company_settings"
    __table_args__ = (
        UniqueConstraint("company_id", name="uq_tds_settings_company"),
        CheckConstraint(
            "deductor_category IN ('COMPANY', 'PARTNERSHIP_FIRM', 'INDIVIDUAL_HUF', 'GOVERNMENT', 'LOCAL_AUTHORITY', 'AOP_BOI', 'TRUST')",
            name="tds_settings_valid_category",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    tan: Mapped[str | None] = mapped_column(String(10), nullable=True)
    pan: Mapped[str | None] = mapped_column(String(10), nullable=True)
    deductor_category: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPANY")
    responsible_person_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    responsible_person_designation: Mapped[str | None] = mapped_column(String(80), nullable=True)
    responsible_person_pan: Mapped[str | None] = mapped_column(String(10), nullable=True)
    responsible_person_email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    responsible_person_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    state_code: Mapped[str | None] = mapped_column(String(2), nullable=True)

    default_tds_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_tcs_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    default_interest_late_fee_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )

    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNVERIFIED_USER_CONFIGURED"
    )
    verified_by_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class TdsParty(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Deductee (Vendor) / Collectee (Buyer) master with PAN & Lower/Nil Deduction certificate."""

    __tablename__ = "tds_parties"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_tds_party_company_code"),
        UniqueConstraint("company_id", "ledger_id", name="uq_tds_party_company_ledger"),
        CheckConstraint("party_role IN ('DEDUCTEE', 'COLLECTEE', 'BOTH')", name="tds_party_valid_role"),
        CheckConstraint(
            "deductee_type IN ('COMPANY', 'INDIVIDUAL_HUF', 'PARTNERSHIP_LLP', 'GOVT_BODY', 'NON_RESIDENT', 'OTHER')",
            name="tds_party_valid_type",
        ),
        CheckConstraint(
            "pan_status IN ('VALID_FORMAT', 'NO_PAN_OR_INVALID', 'INOPERATIVE_PAN', 'USER_VERIFIED')",
            name="tds_party_valid_pan_status",
        ),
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
    party_role: Mapped[str] = mapped_column(String(12), nullable=False, default="DEDUCTEE")
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    deductee_type: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPANY")
    residential_status: Mapped[str] = mapped_column(String(16), nullable=False, default="RESIDENT")
    pan: Mapped[str | None] = mapped_column(String(10), nullable=True)
    pan_status: Mapped[str] = mapped_column(String(24), nullable=False, default="NO_PAN_OR_INVALID")
    pan_aadhaar_linked: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    lower_deduction_cert_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lower_deduction_rate: Mapped[Decimal | None] = mapped_column(Numeric(7, 4, asdecimal=True), nullable=True)
    lower_cert_valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    lower_cert_valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    lower_cert_limit: Mapped[Decimal | None] = mapped_column(MoneyNumeric, nullable=True)

    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    ledger = relationship("Ledger", foreign_keys=[ledger_id])


class TdsSectionRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Versioned, effective-dated user-configured TDS or TCS statutory section rule."""

    __tablename__ = "tds_section_rules"
    __table_args__ = (
        UniqueConstraint("company_id", "tax_type", "section_code", "version", name="uq_tds_rule_company_sec_ver"),
        CheckConstraint("tax_type IN ('TDS', 'TCS')", name="tds_rule_valid_tax_type"),
        CheckConstraint("return_form_type IN ('26Q', '27Q', '27EQ', '24Q', 'OTHER')", name="tds_rule_valid_form"),
        CheckConstraint(
            "deductee_type IN ('COMPANY', 'INDIVIDUAL_HUF', 'PARTNERSHIP_LLP', 'GOVT_BODY', 'NON_RESIDENT', 'OTHER', 'ALL')",
            name="tds_rule_valid_deductee_type",
        ),
        CheckConstraint(
            "threshold_mode IN ('NONE', 'SINGLE_OR_CUMULATIVE_WHOLE', 'CUMULATIVE_EXCESS_ONLY')",
            name="tds_rule_valid_thresh_mode",
        ),
        CheckConstraint(
            "base_rate_percent >= 0 AND surcharge_percent >= 0 AND health_education_cess_percent >= 0",
            name="tds_rule_rates_non_neg",
        ),
        CheckConstraint(
            "single_txn_threshold >= 0 AND cumulative_fy_threshold >= 0",
            name="tds_rule_thresholds_non_neg",
        ),
        CheckConstraint("verification_status IN ('PENDING_VERIFICATION', 'VERIFIED')", name="tds_rule_valid_verif"),
        Index("ix_tds_rule_lookup", "company_id", "tax_type", "section_code", "effective_from"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    tax_type: Mapped[str] = mapped_column(String(3), nullable=False)  # TDS | TCS
    section_code: Mapped[str] = mapped_column(String(24), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    return_form_type: Mapped[str] = mapped_column(String(12), nullable=False, default="26Q")
    deductee_type: Mapped[str] = mapped_column(String(24), nullable=False, default="ALL")
    nature_of_payment: Mapped[str] = mapped_column(String(200), nullable=False)

    base_rate_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), nullable=False)
    surcharge_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    health_education_cess_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    higher_rate_no_pan_percent: Mapped[Decimal | None] = mapped_column(Numeric(7, 4, asdecimal=True), nullable=True)

    single_txn_threshold: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    cumulative_fy_threshold: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    threshold_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="NONE")

    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    liability_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )

    official_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING_VERIFICATION")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class TdsDocumentSequence(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-company, per-FY transaction-safe sequence for TDS deductions and challans."""

    __tablename__ = "tds_document_sequences"
    __table_args__ = (
        UniqueConstraint("company_id", "financial_year_id", "doc_type", name="uq_tds_seq_company_fy_type"),
        CheckConstraint("next_number >= 1", name="tds_seq_next_positive"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    financial_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("financial_years.id", ondelete="CASCADE"), nullable=False
    )
    doc_type: Mapped[str] = mapped_column(String(24), nullable=False)  # TDS_DEDUCTION | TCS_COLLECTION | CHALLAN
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    next_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    padding: Mapped[int] = mapped_column(Integer, default=5, nullable=False)


class TdsTransaction(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Deduction / Collection transaction ledger entry with threshold snapshot, GL voucher & challan tracking."""

    __tablename__ = "tds_transactions"
    __table_args__ = (
        CheckConstraint("tax_type IN ('TDS', 'TCS')", name="tds_txn_valid_tax_type"),
        CheckConstraint("quarter IN ('Q1', 'Q2', 'Q3', 'Q4')", name="tds_txn_valid_quarter"),
        CheckConstraint(
            "posting_mode IN ('DEDUCT_WITH_EXPENSE', 'RECLASSIFY_FROM_PARTY', 'WITHHOLDING_ONLY')",
            name="tds_txn_valid_post_mode",
        ),
        CheckConstraint(
            "status IN ('DEDUCTED', 'CHALLAN_ALLOCATED', 'DEPOSITED', 'REVERSED')",
            name="tds_txn_valid_status",
        ),
        CheckConstraint("gross_amount > 0 AND total_tax >= 0 AND deposited_amount >= 0", name="tds_txn_amounts_valid"),
        Index("ix_tds_txn_company_fy_q", "company_id", "financial_year_id", "quarter"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    financial_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False
    )
    deduction_number: Mapped[str] = mapped_column(String(48), nullable=False)
    tax_type: Mapped[str] = mapped_column(String(3), nullable=False)
    section_rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tds_section_rules.id", ondelete="RESTRICT"), nullable=False
    )
    section_code: Mapped[str] = mapped_column(String(24), nullable=False)
    return_form_type: Mapped[str] = mapped_column(String(12), nullable=False)

    party_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tds_parties.id", ondelete="RESTRICT"), nullable=False
    )
    txn_date: Mapped[date] = mapped_column(Date, nullable=False)
    quarter: Mapped[str] = mapped_column(String(2), nullable=False)

    gross_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)
    ytd_prior_gross: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    taxable_base_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    applied_rate_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    base_tax_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    surcharge_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    cess_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_tax: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    net_party_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    deposited_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    posting_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="RECLASSIFY_FROM_PARTY")
    expense_or_income_ledger_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True
    )
    liability_ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    source_gst_invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("gst_invoices.id", ondelete="SET NULL"), nullable=True
    )

    applied_exception_type: Mapped[str] = mapped_column(String(32), nullable=False, default="STANDARD_RATE")
    exception_notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="DEDUCTED")
    reference_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    narration: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    party: Mapped[TdsParty] = relationship(foreign_keys=[party_id])
    section_rule: Mapped[TdsSectionRule] = relationship(foreign_keys=[section_rule_id])


class TdsChallan(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Government deposit challan (BSR Code + CIN + Tax/Interest/Fee breakdown) with GL Payment posting."""

    __tablename__ = "tds_challans"
    __table_args__ = (
        CheckConstraint("tax_type IN ('TDS', 'TCS')", name="tds_challan_valid_tax_type"),
        CheckConstraint("quarter IN ('Q1', 'Q2', 'Q3', 'Q4')", name="tds_challan_valid_quarter"),
        CheckConstraint("status IN ('DRAFT', 'PAID')", name="tds_challan_valid_status"),
        CheckConstraint(
            "tax_amount >= 0 AND interest_amount >= 0 AND late_fee_amount >= 0 AND penalty_amount >= 0 AND total_amount > 0",
            name="tds_challan_amounts_valid",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    financial_year_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False
    )
    challan_number: Mapped[str] = mapped_column(String(48), nullable=False)
    tax_type: Mapped[str] = mapped_column(String(3), nullable=False)
    section_code: Mapped[str] = mapped_column(String(24), nullable=False)
    quarter: Mapped[str] = mapped_column(String(2), nullable=False)

    bsr_code: Mapped[str] = mapped_column(String(7), nullable=False)
    challan_serial_no: Mapped[str] = mapped_column(String(16), nullable=False)
    deposit_date: Mapped[date] = mapped_column(Date, nullable=False)
    minor_head_code: Mapped[str] = mapped_column(String(12), nullable=False, default="200")
    bank_ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )
    liability_ledger_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False
    )

    tax_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    interest_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    late_fee_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    penalty_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    status: Mapped[str] = mapped_column(String(12), nullable=False, default="DRAFT")
    voucher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    allocations: Mapped[list["TdsChallanAllocation"]] = relationship(
        back_populates="challan", cascade="all, delete-orphan"
    )


class TdsChallanAllocation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Links a TdsChallan deposit to individual TdsTransaction deduction entries."""

    __tablename__ = "tds_challan_allocations"
    __table_args__ = (
        UniqueConstraint("challan_id", "tds_transaction_id", name="uq_tds_challan_alloc_pair"),
        CheckConstraint("allocated_amount > 0", name="tds_alloc_positive"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    challan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tds_challans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tds_transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tds_transactions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    allocated_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, nullable=False)

    challan: Mapped[TdsChallan] = relationship(back_populates="allocations")
    tds_transaction: Mapped[TdsTransaction] = relationship(foreign_keys=[tds_transaction_id])
