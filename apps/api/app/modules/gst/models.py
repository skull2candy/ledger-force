"""Normalized PostgreSQL models for Indian GST Sales, Purchase, Tax Rules, and Reconciliation."""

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


class GstCompanySettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-company GST registration, default tax ledgers, and compliance verification metadata."""

    __tablename__ = "gst_company_settings"
    __table_args__ = (
        UniqueConstraint("company_id", name="uq_gst_settings_company"),
        CheckConstraint(
            "registration_type IN ('REGULAR', 'COMPOSITION', 'UNREGISTERED', 'SEZ_WITH_PAY', 'SEZ_WITHOUT_PAY', 'OVERSEAS', 'DEEMED_EXPORT')",
            name="gst_settings_valid_reg_type",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    state_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    registration_type: Mapped[str] = mapped_column(String(24), nullable=False, default="REGULAR")

    output_cgst_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)
    output_sgst_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)
    output_igst_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)
    output_cess_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)

    input_cgst_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)
    input_sgst_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)
    input_igst_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)
    input_cess_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)

    rcm_cgst_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)
    rcm_sgst_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)
    rcm_igst_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)
    rcm_cess_payable_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)

    round_off_ledger_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="SET NULL"), nullable=True)

    e_invoice_threshold_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    eway_bill_threshold_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    rule_verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNVERIFIED_USER_CONFIGURED"
    )
    verified_by_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class GstParty(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Customer and supplier master with GSTIN, PAN, and Place of Supply metadata."""

    __tablename__ = "gst_parties"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_gst_parties_company_code"),
        UniqueConstraint("company_id", "ledger_id", name="uq_gst_parties_company_ledger"),
        CheckConstraint("party_type IN ('CUSTOMER', 'SUPPLIER', 'BOTH')", name="gst_party_valid_type"),
        CheckConstraint(
            "registration_type IN ('REGULAR', 'COMPOSITION', 'UNREGISTERED', 'SEZ_WITH_PAY', 'SEZ_WITHOUT_PAY', 'OVERSEAS', 'DEEMED_EXPORT')",
            name="gst_party_valid_reg_type",
        ),
        Index("ix_gst_parties_org_company", "organization_id", "company_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    ledger_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False)
    party_type: Mapped[str] = mapped_column(String(16), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    trade_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    registration_type: Mapped[str] = mapped_column(String(24), nullable=False, default="REGULAR")
    gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    pan: Mapped[str | None] = mapped_column(String(10), nullable=True)
    state_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    billing_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    shipping_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    credit_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    ledger = relationship("Ledger")


class HsnSacCode(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Goods (HSN) and Services (SAC) classification master."""

    __tablename__ = "hsn_sac_codes"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_hsn_sac_company_code"),
        CheckConstraint("supply_type IN ('GOODS', 'SERVICES')", name="hsn_sac_valid_supply_type"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(12), nullable=False)
    supply_type: Mapped[str] = mapped_column(String(12), nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    uqc: Mapped[str] = mapped_column(String(12), nullable=False, default="NOS")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class GstTaxRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Configurable, versioned, effective-dated GST tax rule."""

    __tablename__ = "gst_tax_rules"
    __table_args__ = (
        UniqueConstraint("company_id", "rule_code", "version", name="uq_gst_rule_company_code_ver"),
        CheckConstraint("supply_type IN ('GOODS', 'SERVICES', 'ALL')", name="gst_rule_valid_supply_type"),
        CheckConstraint("taxability IN ('TAXABLE', 'EXEMPT', 'NIL_RATED', 'NON_GST')", name="gst_rule_valid_taxability"),
        CheckConstraint("cgst_rate >= 0 AND cgst_rate <= 100", name="gst_rule_cgst_range"),
        CheckConstraint("sgst_rate >= 0 AND sgst_rate <= 100", name="gst_rule_sgst_range"),
        CheckConstraint("igst_rate >= 0 AND igst_rate <= 100", name="gst_rule_igst_range"),
        CheckConstraint("cess_rate >= 0 AND cess_rate <= 100", name="gst_rule_cess_range"),
        CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="gst_rule_valid_dates"),
        Index("ix_gst_rules_company_effective", "company_id", "effective_from", "effective_to"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_code: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    hsn_sac_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("hsn_sac_codes.id", ondelete="SET NULL"), nullable=True)
    supply_type: Mapped[str] = mapped_column(String(12), nullable=False, default="ALL")
    taxability: Mapped[str] = mapped_column(String(16), nullable=False, default="TAXABLE")
    cgst_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    sgst_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    igst_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    cess_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    is_reverse_charge_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    itc_eligible_default: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    notification_reference: Mapped[str | None] = mapped_column(String(160), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING_VERIFICATION")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    hsn_sac: Mapped[HsnSacCode | None] = relationship()


class GstDocumentSequence(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-company, per-FY, per-document-type GST numbering sequence."""

    __tablename__ = "gst_document_sequences"
    __table_args__ = (
        UniqueConstraint("company_id", "financial_year_id", "document_type", name="uq_gst_seq_company_fy_type"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    financial_year_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("financial_years.id", ondelete="CASCADE"), nullable=False)
    document_type: Mapped[str] = mapped_column(String(20), nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    next_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    padding: Mapped[int] = mapped_column(Integer, default=5, nullable=False)


class GstInvoice(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Unified GST Tax Document for Sales Invoices, Purchase Bills, Credit Notes, and Debit Notes."""

    __tablename__ = "gst_invoices"
    __table_args__ = (
        UniqueConstraint("company_id", "financial_year_id", "document_type", "document_number", name="uq_gst_inv_company_fy_type_num"),
        CheckConstraint("document_type IN ('SALES_INVOICE', 'PURCHASE_BILL', 'CREDIT_NOTE', 'DEBIT_NOTE')", name="gst_inv_valid_doc_type"),
        CheckConstraint("status IN ('DRAFT', 'POSTED', 'CANCELLED')", name="gst_inv_valid_status"),
        CheckConstraint("supply_scope IN ('INTRA_STATE', 'INTER_STATE')", name="gst_inv_valid_scope"),
        CheckConstraint("pricing_mode IN ('EXCLUSIVE', 'INCLUSIVE')", name="gst_inv_valid_pricing"),
        CheckConstraint("itc_eligibility IN ('ELIGIBLE', 'INELIGIBLE', 'BLOCKED', 'NOT_APPLICABLE')", name="gst_inv_valid_itc"),
        Index("ix_gst_invoices_org_company_date", "organization_id", "company_id", "document_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    financial_year_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False)
    branch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=True)

    document_type: Mapped[str] = mapped_column(String(20), nullable=False)
    document_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    document_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    party_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("gst_parties.id", ondelete="RESTRICT"), nullable=False)
    original_invoice_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("gst_invoices.id", ondelete="RESTRICT"), nullable=True)
    supplier_invoice_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    supplier_invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    place_of_supply_state_code: Mapped[str] = mapped_column(String(2), nullable=False)
    company_state_code: Mapped[str] = mapped_column(String(2), nullable=False)
    supply_scope: Mapped[str] = mapped_column(String(16), nullable=False)
    pricing_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="EXCLUSIVE")
    is_reverse_charge: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    itc_eligibility: Mapped[str] = mapped_column(String(16), nullable=False, default="NOT_APPLICABLE")

    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    exchange_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6, asdecimal=True), default=Decimal("1.000000"), nullable=False)

    gross_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    discount_total: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    taxable_value: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    cgst_total: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    sgst_total: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    igst_total: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    cess_total: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    round_off_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    voucher_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("vouchers.id", ondelete="RESTRICT"), nullable=True)

    e_invoice_status: Mapped[str] = mapped_column(String(32), nullable=False, default="NOT_APPLICABLE")
    irn: Mapped[str | None] = mapped_column(String(64), nullable=True)
    eway_bill_status: Mapped[str] = mapped_column(String(32), nullable=False, default="NOT_APPLICABLE")
    eway_bill_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    posted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    party: Mapped[GstParty] = relationship()
    lines: Mapped[list["GstInvoiceLine"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="GstInvoiceLine.line_number.asc()",
    )


class GstInvoiceLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Line item with HSN/SAC, pricing calculation, and tax breakdown."""

    __tablename__ = "gst_invoice_lines"
    __table_args__ = (
        UniqueConstraint("invoice_id", "line_number", name="uq_gst_inv_line_num"),
        CheckConstraint("quantity > 0", name="gst_line_qty_positive"),
        CheckConstraint("unit_price >= 0", name="gst_line_price_non_negative"),
        CheckConstraint("taxable_value >= 0", name="gst_line_taxable_non_negative"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("gst_invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)

    hsn_sac_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("hsn_sac_codes.id", ondelete="SET NULL"), nullable=True)
    hsn_sac_code: Mapped[str | None] = mapped_column(String(12), nullable=True)
    supply_type: Mapped[str] = mapped_column(String(12), nullable=False, default="GOODS")
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    account_ledger_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False)
    stock_item_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("stock_items.id", ondelete="SET NULL"), nullable=True)
    godown_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("stock_batches.id", ondelete="SET NULL"), nullable=True)
    txn_unit_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="SET NULL"), nullable=True)
    serial_numbers_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    uqc: Mapped[str] = mapped_column(String(12), nullable=False, default="NOS")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4, asdecimal=True), nullable=False)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    tax_rule_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("gst_tax_rules.id", ondelete="SET NULL"), nullable=True)
    taxability: Mapped[str] = mapped_column(String(16), nullable=False, default="TAXABLE")
    cgst_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    sgst_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    igst_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)
    cess_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4, asdecimal=True), default=Decimal("0.0000"), nullable=False)

    taxable_value: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    cgst_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    sgst_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    igst_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    cess_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)

    invoice: Mapped[GstInvoice] = relationship(back_populates="lines")
    account_ledger = relationship("Ledger")


class GstReconciliationRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stores GSTR-2B/2A portal comparison outcomes against posted purchase books."""

    __tablename__ = "gst_reconciliation_records"
    __table_args__ = (
        Index("ix_gst_recon_company_date", "company_id", "document_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    counterparty_gstin: Mapped[str] = mapped_column(String(15), nullable=False)
    document_number: Mapped[str] = mapped_column(String(64), nullable=False)
    document_date: Mapped[date] = mapped_column(Date, nullable=False)
    portal_taxable_value: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    portal_tax_total: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    books_taxable_value: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    books_tax_total: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    variance_amount: Mapped[Decimal] = mapped_column(MoneyNumeric, default=zero_money, nullable=False)
    match_status: Mapped[str] = mapped_column(String(24), nullable=False)
    matched_invoice_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("gst_invoices.id", ondelete="SET NULL"), nullable=True)
    reconciled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
