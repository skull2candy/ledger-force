"""Indian GST Sales, Purchase, Versioned Tax Rule Engine, GL Posting, Returns, and Reconciliation."""

import json
import uuid
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from fastapi import status
from sqlalchemy import asc, desc, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.modules.companies.models import Branch, Company, FinancialYear
from app.modules.gst.models import (
    GstCompanySettings,
    GstDocumentSequence,
    GstInvoice,
    GstInvoiceLine,
    GstParty,
    GstReconciliationRecord,
    GstTaxRule,
    HsnSacCode,
)
from app.modules.gst.schemas import (
    GstInvoiceCreateRequest,
    GstPartyCreateRequest,
    Gstr1SummaryResponse,
    Gstr3bSummaryResponse,
    GstReconciliationInputRow,
    GstSettingsUpsertRequest,
    GstTaxRuleCreateRequest,
    HsnSacCreateRequest,
)
from app.modules.ledger.models import JournalEntry
from app.modules.ledger.schemas import VoucherCreateRequest, VoucherLineInput
from app.modules.ledger.service import create_draft_voucher, post_voucher
from app.modules.masters.models import Ledger

GST_DOC_PREFIXES: dict[str, str] = {
    "SALES_INVOICE": "SINV",
    "PURCHASE_BILL": "PBIL",
    "CREDIT_NOTE": "GCN",
    "DEBIT_NOTE": "GDN",
}

DOC_TYPE_TO_VOUCHER_TYPE: dict[str, str] = {
    "SALES_INVOICE": "SALES",
    "PURCHASE_BILL": "PURCHASE",
    "CREDIT_NOTE": "CREDIT_NOTE",
    "DEBIT_NOTE": "DEBIT_NOTE",
}

COMPLIANCE_VERIFICATION_NOTICE = (
    "Tax rules, rates, thresholds, and return summaries are configurable and depend on "
    "user-entered parameters. Verify all rates, HSN/SAC classifications, RCM applicability, "
    "ITC Section 17(5) restrictions, and filing eligibility against official CBIC notifications "
    "and GST Portal ledgers prior to statutory filing."
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _fy_tag(fy: FinancialYear) -> str:
    return f"{fy.start_date.strftime('%y')}-{fy.end_date.strftime('%y')}"


def get_or_init_gst_settings(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company: Company,
) -> GstCompanySettings:
    """Return company GST settings or create default unverified settings record."""
    settings = db.scalar(
        select(GstCompanySettings).where(
            GstCompanySettings.organization_id == organization_id,
            GstCompanySettings.company_id == company.id,
        )
    )
    if settings is None:
        settings = GstCompanySettings(
            organization_id=organization_id,
            company_id=company.id,
            gstin=company.tax_registration_id if company.tax_registration_id and len(company.tax_registration_id) == 15 else None,
            state_code=company.state_code,
            registration_type="REGULAR",
            rule_verification_status="UNVERIFIED_USER_CONFIGURED",
        )
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def upsert_gst_settings(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: GstSettingsUpsertRequest,
    request_id: str | None,
    ip_address: str | None,
) -> GstCompanySettings:
    """Update company GST registration and default tax ledger mappings."""
    settings = get_or_init_gst_settings(
        db, organization_id=ctx.organization.id, company=company
    )
    ledger_fields = (
        "output_cgst_ledger_id",
        "output_sgst_ledger_id",
        "output_igst_ledger_id",
        "output_cess_ledger_id",
        "input_cgst_ledger_id",
        "input_sgst_ledger_id",
        "input_igst_ledger_id",
        "input_cess_ledger_id",
        "rcm_cgst_payable_ledger_id",
        "rcm_sgst_payable_ledger_id",
        "rcm_igst_payable_ledger_id",
        "rcm_cess_payable_ledger_id",
        "round_off_ledger_id",
    )
    supplied_ids = {
        getattr(payload, f) for f in ledger_fields if getattr(payload, f) is not None
    }
    if supplied_ids:
        valid_ids = set(
            db.scalars(
                select(Ledger.id).where(
                    Ledger.id.in_(supplied_ids),
                    Ledger.organization_id == ctx.organization.id,
                    Ledger.company_id == company.id,
                )
            ).all()
        )
        missing = supplied_ids - valid_ids
        if missing:
            raise AppError(
                code="LEDGER_NOT_FOUND",
                message="One or more GST default ledgers do not belong to this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    settings.gstin = payload.gstin
    settings.state_code = payload.state_code
    settings.registration_type = payload.registration_type
    for field in ledger_fields:
        setattr(settings, field, getattr(payload, field))
    settings.e_invoice_threshold_note = payload.e_invoice_threshold_note
    settings.eway_bill_threshold_note = payload.eway_bill_threshold_note
    settings.rule_verification_status = payload.rule_verification_status
    settings.verified_by_note = payload.verified_by_note

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="gst.settings.updated",
        entity_type="gst_company_settings",
        entity_id=str(settings.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"gstin": settings.gstin, "state_code": settings.state_code},
    )
    db.commit()
    db.refresh(settings)
    return settings


def create_gst_party(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: GstPartyCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> GstParty:
    """Create a Customer/Supplier GST master linked to a DEBTOR/CREDITOR ledger."""
    ledger = db.scalar(
        select(Ledger).where(
            Ledger.id == payload.ledger_id,
            Ledger.organization_id == ctx.organization.id,
            Ledger.company_id == company.id,
        )
    )
    if ledger is None:
        raise AppError(
            code="LEDGER_NOT_FOUND",
            message="Linked accounting ledger not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if ledger.ledger_type not in ("DEBTOR", "CREDITOR"):
        raise AppError(
            code="INVALID_PARTY_LEDGER_TYPE",
            message="Party master must link to a DEBTOR or CREDITOR ledger.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    if db.scalar(select(GstParty.id).where(GstParty.company_id == company.id, GstParty.code == payload.code)) is not None:
        raise AppError(
            code="DUPLICATE_PARTY_CODE",
            message=f"Party code '{payload.code}' already exists in this company.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if db.scalar(select(GstParty.id).where(GstParty.company_id == company.id, GstParty.ledger_id == ledger.id)) is not None:
        raise AppError(
            code="LEDGER_ALREADY_LINKED_TO_PARTY",
            message="This ledger is already linked to another GST party.",
            status_code=status.HTTP_409_CONFLICT,
        )

    party = GstParty(
        organization_id=ctx.organization.id,
        company_id=company.id,
        ledger_id=ledger.id,
        party_type=payload.party_type,
        code=payload.code,
        legal_name=payload.legal_name.strip(),
        trade_name=payload.trade_name.strip() if payload.trade_name else None,
        registration_type=payload.registration_type,
        gstin=payload.gstin,
        pan=payload.pan,
        state_code=payload.state_code,
        billing_address=payload.billing_address,
        shipping_address=payload.shipping_address,
        email=payload.email,
        phone=payload.phone,
        credit_days=payload.credit_days,
    )
    db.add(party)
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="gst.party.created",
        entity_type="gst_party",
        entity_id=str(party.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": party.code, "gstin": party.gstin, "registration_type": party.registration_type},
    )
    db.commit()
    db.refresh(party)
    return party


def create_hsn_sac_code(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: HsnSacCreateRequest,
) -> HsnSacCode:
    """Create an HSN (Goods) or SAC (Services) classification master."""
    if db.scalar(select(HsnSacCode.id).where(HsnSacCode.company_id == company.id, HsnSacCode.code == payload.code)) is not None:
        raise AppError(
            code="DUPLICATE_HSN_SAC_CODE",
            message=f"HSN/SAC code '{payload.code}' already exists in this company.",
            status_code=status.HTTP_409_CONFLICT,
        )
    item = HsnSacCode(
        organization_id=ctx.organization.id,
        company_id=company.id,
        code=payload.code,
        supply_type=payload.supply_type,
        description=payload.description.strip(),
        uqc=payload.uqc,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def create_tax_rule(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: GstTaxRuleCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> GstTaxRule:
    """Create a versioned, effective-dated GST tax rule."""
    if payload.hsn_sac_id is not None:
        hsn = db.scalar(
            select(HsnSacCode).where(
                HsnSacCode.id == payload.hsn_sac_id,
                HsnSacCode.organization_id == ctx.organization.id,
                HsnSacCode.company_id == company.id,
            )
        )
        if hsn is None:
            raise AppError(
                code="HSN_SAC_NOT_FOUND",
                message="HSN/SAC code not found in this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    dup = db.scalar(
        select(GstTaxRule.id).where(
            GstTaxRule.company_id == company.id,
            GstTaxRule.rule_code == payload.rule_code,
            GstTaxRule.version == payload.version,
        )
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_TAX_RULE_VERSION",
            message=f"Tax rule '{payload.rule_code}' v{payload.version} already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    rule = GstTaxRule(
        organization_id=ctx.organization.id,
        company_id=company.id,
        rule_code=payload.rule_code,
        version=payload.version,
        hsn_sac_id=payload.hsn_sac_id,
        supply_type=payload.supply_type,
        taxability=payload.taxability,
        cgst_rate=_q4(payload.cgst_rate),
        sgst_rate=_q4(payload.sgst_rate),
        igst_rate=_q4(payload.igst_rate),
        cess_rate=_q4(payload.cess_rate),
        is_reverse_charge_default=payload.is_reverse_charge_default,
        itc_eligible_default=payload.itc_eligible_default,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        notification_reference=payload.notification_reference,
        verification_status=payload.verification_status,
    )
    db.add(rule)
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="gst.tax_rule.created",
        entity_type="gst_tax_rule",
        entity_id=str(rule.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "rule_code": rule.rule_code,
            "version": rule.version,
            "effective_from": rule.effective_from.isoformat(),
            "igst_rate": str(rule.igst_rate),
        },
    )
    db.commit()
    db.refresh(rule)
    return rule


def _resolve_tax_rule_for_line(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    document_date: date,
    tax_rule_id: uuid.UUID | None,
    hsn_sac_id: uuid.UUID | None,
    supply_type: str,
) -> GstTaxRule:
    """Resolve an effective-dated versioned GST tax rule without guessing or hardcoding rates."""
    if tax_rule_id is not None:
        rule = db.scalar(
            select(GstTaxRule).where(
                GstTaxRule.id == tax_rule_id,
                GstTaxRule.organization_id == organization_id,
                GstTaxRule.company_id == company_id,
                GstTaxRule.is_active.is_(True),
            )
        )
        if rule is None:
            raise AppError(
                code="TAX_RULE_NOT_FOUND",
                message="Selected tax rule not found or inactive in this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if not (rule.effective_from <= document_date and (rule.effective_to is None or rule.effective_to >= document_date)):
            raise AppError(
                code="TAX_RULE_NOT_EFFECTIVE",
                message=(
                    f"Tax rule '{rule.rule_code}' v{rule.version} is not effective on "
                    f"{document_date.isoformat()}."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return rule

    candidates = list(
        db.scalars(
            select(GstTaxRule)
            .where(
                GstTaxRule.organization_id == organization_id,
                GstTaxRule.company_id == company_id,
                GstTaxRule.is_active.is_(True),
                GstTaxRule.effective_from <= document_date,
                (GstTaxRule.effective_to.is_(None) | (GstTaxRule.effective_to >= document_date)),
            )
            .order_by(desc(GstTaxRule.version))
        ).all()
    )
    if hsn_sac_id is not None:
        for c in candidates:
            if c.hsn_sac_id == hsn_sac_id:
                return c
    for c in candidates:
        if c.hsn_sac_id is None and c.supply_type in (supply_type, "ALL"):
            return c

    raise AppError(
        code="TAX_RULE_NOT_CONFIGURED",
        message=(
            f"No active versioned GST tax rule found for {document_date.isoformat()}. "
            "Configure an effective-dated tax rule first."
        ),
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
    )


def create_gst_invoice(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: GstInvoiceCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> GstInvoice:
    """Create a DRAFT GST Sales Invoice, Purchase Bill, Credit Note, or Debit Note."""
    settings = get_or_init_gst_settings(db, organization_id=ctx.organization.id, company=company)
    company_state = settings.state_code or company.state_code
    if not company_state:
        raise AppError(
            code="COMPANY_STATE_CODE_REQUIRED",
            message="Configure company GST State Code in GST Settings before creating GST documents.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    fy_id = payload.financial_year_id or (ctx.financial_year.id if ctx.financial_year else None)
    if fy_id is not None:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.id == fy_id,
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
        )
    else:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
                FinancialYear.start_date <= payload.document_date,
                FinancialYear.end_date >= payload.document_date,
            )
        )
    if fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message="No financial year found covering the document date.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if fy.status != "OPEN":
        raise AppError(
            code="FINANCIAL_PERIOD_LOCKED",
            message=f"Financial year '{fy.label}' is {fy.status}.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if not (fy.start_date <= payload.document_date <= fy.end_date):
        raise AppError(
            code="DOCUMENT_DATE_OUT_OF_PERIOD",
            message=f"Document date {payload.document_date.isoformat()} falls outside {fy.label}.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    if payload.branch_id is not None:
        branch = db.scalar(
            select(Branch).where(
                Branch.id == payload.branch_id,
                Branch.organization_id == ctx.organization.id,
                Branch.company_id == company.id,
                Branch.is_active.is_(True),
            )
        )
        if branch is None:
            raise AppError(
                code="BRANCH_NOT_FOUND",
                message="Branch not found or inactive.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    party = db.scalar(
        select(GstParty).where(
            GstParty.id == payload.party_id,
            GstParty.organization_id == ctx.organization.id,
            GstParty.company_id == company.id,
            GstParty.is_active.is_(True),
        )
    )
    if party is None:
        raise AppError(
            code="PARTY_NOT_FOUND",
            message="GST party not found or inactive in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    pos_state = payload.place_of_supply_state_code or party.state_code or company_state
    supply_scope = (
        "INTER_STATE"
        if pos_state != company_state
        or party.registration_type in ("SEZ_WITH_PAY", "SEZ_WITHOUT_PAY", "OVERSEAS")
        else "INTRA_STATE"
    )

    if payload.original_invoice_id is not None:
        orig_inv = db.scalar(
            select(GstInvoice).where(
                GstInvoice.id == payload.original_invoice_id,
                GstInvoice.organization_id == ctx.organization.id,
                GstInvoice.company_id == company.id,
            )
        )
        if orig_inv is None:
            raise AppError(
                code="ORIGINAL_INVOICE_NOT_FOUND",
                message="Referenced original invoice/bill not found in this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    itc_elig = payload.itc_eligibility
    if itc_elig is None:
        itc_elig = (
            "ELIGIBLE"
            if payload.document_type in ("PURCHASE_BILL", "DEBIT_NOTE")
            else "NOT_APPLICABLE"
        )

    gross_total = Decimal("0.0000")
    discount_total = Decimal("0.0000")
    taxable_total = Decimal("0.0000")
    cgst_total = Decimal("0.0000")
    sgst_total = Decimal("0.0000")
    igst_total = Decimal("0.0000")
    cess_total = Decimal("0.0000")
    computed_lines: list[GstInvoiceLine] = []

    for idx, line_in in enumerate(payload.lines, start=1):
        acct_ledger = db.scalar(
            select(Ledger).where(
                Ledger.id == line_in.account_ledger_id,
                Ledger.organization_id == ctx.organization.id,
                Ledger.company_id == company.id,
                Ledger.status == "ACTIVE",
            )
        )
        if acct_ledger is None:
            raise AppError(
                code="LEDGER_NOT_FOUND",
                message=f"Line {idx}: revenue/expense ledger not found or inactive.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        hsn_code_str: str | None = None
        if line_in.hsn_sac_id is not None:
            hsn = db.scalar(
                select(HsnSacCode).where(
                    HsnSacCode.id == line_in.hsn_sac_id,
                    HsnSacCode.organization_id == ctx.organization.id,
                    HsnSacCode.company_id == company.id,
                )
            )
            if hsn is None:
                raise AppError(
                    code="HSN_SAC_NOT_FOUND",
                    message=f"Line {idx}: HSN/SAC code not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            hsn_code_str = hsn.code

        rule = _resolve_tax_rule_for_line(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            document_date=payload.document_date,
            tax_rule_id=line_in.tax_rule_id,
            hsn_sac_id=line_in.hsn_sac_id,
            supply_type=line_in.supply_type,
        )

        # Composition / SEZ without payment / non-taxable rules apply 0% tax
        zero_tax = (
            rule.taxability != "TAXABLE"
            or (payload.document_type in ("SALES_INVOICE", "CREDIT_NOTE") and settings.registration_type == "COMPOSITION")
            or party.registration_type == "SEZ_WITHOUT_PAY"
        )
        cgst_rate = Decimal("0.0000") if zero_tax or supply_scope == "INTER_STATE" else rule.cgst_rate
        sgst_rate = Decimal("0.0000") if zero_tax or supply_scope == "INTER_STATE" else rule.sgst_rate
        igst_rate = Decimal("0.0000") if zero_tax or supply_scope == "INTRA_STATE" else rule.igst_rate
        cess_rate = Decimal("0.0000") if zero_tax else rule.cess_rate

        gross = _q2(line_in.quantity * line_in.unit_price)
        disc = _q2(gross * line_in.discount_percent / Decimal("100"))
        net_amt = gross - disc

        if payload.pricing_mode == "INCLUSIVE":
            combined_rate = cgst_rate + sgst_rate + igst_rate + cess_rate
            taxable = _q2(net_amt / (Decimal("1") + combined_rate / Decimal("100")))
            cgst_amt = _q2(taxable * cgst_rate / Decimal("100"))
            sgst_amt = _q2(taxable * sgst_rate / Decimal("100"))
            igst_amt = _q2(taxable * igst_rate / Decimal("100"))
            cess_amt = _q2(taxable * cess_rate / Decimal("100"))
            residual = net_amt - (taxable + cgst_amt + sgst_amt + igst_amt + cess_amt)
            taxable = taxable + residual
            line_total = net_amt
        else:
            taxable = net_amt
            cgst_amt = _q2(taxable * cgst_rate / Decimal("100"))
            sgst_amt = _q2(taxable * sgst_rate / Decimal("100"))
            igst_amt = _q2(taxable * igst_rate / Decimal("100"))
            cess_amt = _q2(taxable * cess_rate / Decimal("100"))
            line_total = taxable + cgst_amt + sgst_amt + igst_amt + cess_amt

        gross_total += _q4(gross)
        discount_total += _q4(disc)
        taxable_total += _q4(taxable)
        cgst_total += _q4(cgst_amt)
        sgst_total += _q4(sgst_amt)
        igst_total += _q4(igst_amt)
        cess_total += _q4(cess_amt)

        computed_lines.append(
            GstInvoiceLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                line_number=idx,
                hsn_sac_id=line_in.hsn_sac_id,
                hsn_sac_code=hsn_code_str,
                supply_type=line_in.supply_type,
                description=line_in.description.strip(),
                account_ledger_id=acct_ledger.id,
                quantity=_q4(line_in.quantity),
                uqc=line_in.uqc.strip().upper(),
                unit_price=_q4(line_in.unit_price),
                discount_percent=_q4(line_in.discount_percent),
                discount_amount=_q4(disc),
                tax_rule_id=rule.id,
                taxability=rule.taxability,
                cgst_rate=cgst_rate,
                sgst_rate=sgst_rate,
                igst_rate=igst_rate,
                cess_rate=cess_rate,
                taxable_value=_q4(taxable),
                cgst_amount=_q4(cgst_amt),
                sgst_amount=_q4(sgst_amt),
                igst_amount=_q4(igst_amt),
                cess_amount=_q4(cess_amt),
                line_total=_q4(line_total),
                stock_item_id=line_in.stock_item_id,
                godown_id=line_in.godown_id,
                batch_id=line_in.batch_id,
                txn_unit_id=line_in.txn_unit_id,
                serial_numbers_json=json.dumps([s.strip() for s in line_in.serial_numbers if s.strip()]) if line_in.serial_numbers else None,
            )
        )

    raw_grand = taxable_total + cgst_total + sgst_total + igst_total + cess_total
    if payload.apply_round_off:
        rounded_grand = _q4(raw_grand.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        round_off = _q4(rounded_grand - raw_grand)
        grand_total = rounded_grand
    else:
        round_off = Decimal("0.0000")
        grand_total = raw_grand

    e_inv_status = (
        "CREDENTIALS_REQUIRED"
        if payload.document_type in ("SALES_INVOICE", "CREDIT_NOTE", "DEBIT_NOTE")
        and party.registration_type in ("REGULAR", "SEZ_WITH_PAY", "SEZ_WITHOUT_PAY", "DEEMED_EXPORT")
        else "NOT_APPLICABLE"
    )

    invoice = GstInvoice(
        organization_id=ctx.organization.id,
        company_id=company.id,
        financial_year_id=fy.id,
        branch_id=payload.branch_id,
        document_type=payload.document_type,
        document_number=None,
        status="DRAFT",
        document_date=payload.document_date,
        due_date=payload.due_date,
        party_id=party.id,
        original_invoice_id=payload.original_invoice_id,
        supplier_invoice_number=payload.supplier_invoice_number.strip() if payload.supplier_invoice_number else None,
        supplier_invoice_date=payload.supplier_invoice_date,
        place_of_supply_state_code=pos_state,
        company_state_code=company_state,
        supply_scope=supply_scope,
        pricing_mode=payload.pricing_mode,
        is_reverse_charge=payload.is_reverse_charge,
        itc_eligibility=itc_elig,
        currency_code=company.base_currency,
        exchange_rate=Decimal("1.000000"),
        gross_amount=gross_total,
        discount_total=discount_total,
        taxable_value=taxable_total,
        cgst_total=cgst_total,
        sgst_total=sgst_total,
        igst_total=igst_total,
        cess_total=cess_total,
        round_off_amount=round_off,
        grand_total=grand_total,
        e_invoice_status=e_inv_status,
        eway_bill_status="CREDENTIALS_REQUIRED" if any(l.supply_type == "GOODS" for l in computed_lines) else "NOT_APPLICABLE",
        notes=payload.notes.strip() if payload.notes else None,
        lines=computed_lines,
    )
    db.add(invoice)
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="gst.invoice.draft_created",
        entity_type="gst_invoice",
        entity_id=str(invoice.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "document_type": invoice.document_type,
            "supply_scope": invoice.supply_scope,
            "pricing_mode": invoice.pricing_mode,
            "taxable_value": str(invoice.taxable_value),
            "grand_total": str(invoice.grand_total),
        },
    )
    db.commit()
    return _load_invoice(db, organization_id=ctx.organization.id, company_id=company.id, invoice_id=invoice.id)


def _allocate_gst_document_number(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    fy: FinancialYear,
    document_type: str,
) -> str:
    prefix = GST_DOC_PREFIXES[document_type]
    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
    if dialect_name == "postgresql":
        db.execute(
            pg_insert(GstDocumentSequence)
            .values(
                id=uuid.uuid4(),
                organization_id=organization_id,
                company_id=company_id,
                financial_year_id=fy.id,
                document_type=document_type,
                prefix=prefix,
                next_number=1,
                padding=5,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
            .on_conflict_do_nothing(
                index_elements=["company_id", "financial_year_id", "document_type"]
            )
        )
        seq = db.scalar(
            select(GstDocumentSequence)
            .where(
                GstDocumentSequence.company_id == company_id,
                GstDocumentSequence.financial_year_id == fy.id,
                GstDocumentSequence.document_type == document_type,
            )
            .with_for_update()
        )
    else:
        seq = db.scalar(
            select(GstDocumentSequence).where(
                GstDocumentSequence.company_id == company_id,
                GstDocumentSequence.financial_year_id == fy.id,
                GstDocumentSequence.document_type == document_type,
            )
        )
        if seq is None:
            seq = GstDocumentSequence(
                organization_id=organization_id,
                company_id=company_id,
                financial_year_id=fy.id,
                document_type=document_type,
                prefix=prefix,
                next_number=1,
                padding=5,
            )
            db.add(seq)
            db.flush()

    assert seq is not None
    num = seq.next_number
    seq.next_number = num + 1
    db.flush()
    return f"{seq.prefix}/{_fy_tag(fy)}/{num:0{seq.padding}d}"


def _load_invoice(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    invoice_id: uuid.UUID,
) -> GstInvoice:
    inv = db.scalar(
        select(GstInvoice)
        .options(
            joinedload(GstInvoice.party),
            joinedload(GstInvoice.lines).joinedload(GstInvoiceLine.account_ledger),
        )
        .where(
            GstInvoice.id == invoice_id,
            GstInvoice.organization_id == organization_id,
            GstInvoice.company_id == company_id,
        )
    )
    if inv is None:
        raise AppError(
            code="GST_INVOICE_NOT_FOUND",
            message="GST document not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return inv


def _require_ledger_id(ledger_id: uuid.UUID | None, label: str) -> uuid.UUID:
    if ledger_id is None:
        raise AppError(
            code="GST_LEDGER_NOT_CONFIGURED",
            message=f"Configure '{label}' in Company GST Settings before posting.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return ledger_id


def post_gst_invoice(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    invoice_id: uuid.UUID,
    request_id: str | None,
    ip_address: str | None,
) -> GstInvoice:
    """Atomically number the GST document and post its double-entry GL voucher."""
    try:
        invoice = _load_invoice(
            db, organization_id=ctx.organization.id, company_id=company.id, invoice_id=invoice_id
        )
        if invoice.status != "DRAFT":
            raise AppError(
                code="GST_DOCUMENT_ALREADY_FINALIZED",
                message=f"Document is already {invoice.status} and cannot be posted.",
                status_code=status.HTTP_409_CONFLICT,
            )

        fy = db.get(FinancialYear, invoice.financial_year_id)
        assert fy is not None
        if fy.status != "OPEN":
            raise AppError(
                code="FINANCIAL_PERIOD_LOCKED",
                message=f"Financial year '{fy.label}' is {fy.status}.",
                status_code=status.HTTP_409_CONFLICT,
            )

        settings = get_or_init_gst_settings(db, organization_id=ctx.organization.id, company=company)
        doc_number = _allocate_gst_document_number(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            fy=fy,
            document_type=invoice.document_type,
        )

        # Build balanced GL voucher lines grouped cleanly by ledger
        gl_lines: list[VoucherLineInput] = []
        tax_sum = invoice.cgst_total + invoice.sgst_total + invoice.igst_total + invoice.cess_total
        is_sales_side = invoice.document_type in ("SALES_INVOICE", "CREDIT_NOTE")
        is_credit_note = invoice.document_type == "CREDIT_NOTE"
        is_debit_note = invoice.document_type == "DEBIT_NOTE"

        if is_sales_side:
            # Sales Invoice: Dr Party (grand_total or taxable if RCM), Cr Revenue, Cr Output Tax
            # Credit Note reverses: Cr Party, Dr Revenue, Dr Output Tax
            party_amt = invoice.taxable_value + invoice.round_off_amount if invoice.is_reverse_charge else invoice.grand_total
            if party_amt > Decimal("0"):
                gl_lines.append(
                    VoucherLineInput(
                        ledger_id=invoice.party.ledger_id,
                        debit_amount=Decimal("0") if is_credit_note else party_amt,
                        credit_amount=party_amt if is_credit_note else Decimal("0"),
                        party_reference=doc_number,
                    )
                )
            by_rev_ledger: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
            for l in invoice.lines:
                by_rev_ledger[l.account_ledger_id] += l.taxable_value
            for lid, amt in by_rev_ledger.items():
                if amt > Decimal("0"):
                    gl_lines.append(
                        VoucherLineInput(
                            ledger_id=lid,
                            debit_amount=amt if is_credit_note else Decimal("0"),
                            credit_amount=Decimal("0") if is_credit_note else amt,
                        )
                    )
            if not invoice.is_reverse_charge:
                for tax_amt, lid_opt, label in (
                    (invoice.cgst_total, settings.output_cgst_ledger_id, "Output CGST Ledger"),
                    (invoice.sgst_total, settings.output_sgst_ledger_id, "Output SGST Ledger"),
                    (invoice.igst_total, settings.output_igst_ledger_id, "Output IGST Ledger"),
                    (invoice.cess_total, settings.output_cess_ledger_id, "Output Cess Ledger"),
                ):
                    if tax_amt > Decimal("0"):
                        gl_lines.append(
                            VoucherLineInput(
                                ledger_id=_require_ledger_id(lid_opt, label),
                                debit_amount=tax_amt if is_credit_note else Decimal("0"),
                                credit_amount=Decimal("0") if is_credit_note else tax_amt,
                            )
                        )
        else:
            # Purchase Bill (or Debit Note reversal)
            # Under RCM, vendor is credited only for taxable_value + round_off; RCM Output Liability is credited & Input ITC (if eligible) is debited!
            party_amt = (
                invoice.taxable_value + invoice.round_off_amount
                if invoice.is_reverse_charge
                else invoice.grand_total
            )
            if party_amt > Decimal("0"):
                gl_lines.append(
                    VoucherLineInput(
                        ledger_id=invoice.party.ledger_id,
                        debit_amount=party_amt if is_debit_note else Decimal("0"),
                        credit_amount=Decimal("0") if is_debit_note else party_amt,
                        party_reference=invoice.supplier_invoice_number or doc_number,
                    )
                )

            by_exp_ledger: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
            itc_eligible = invoice.itc_eligibility == "ELIGIBLE"
            for l in invoice.lines:
                line_tax = l.cgst_amount + l.sgst_amount + l.igst_amount + l.cess_amount
                by_exp_ledger[l.account_ledger_id] += l.taxable_value + (
                    Decimal("0.0000") if itc_eligible else line_tax
                )

            for lid, amt in by_exp_ledger.items():
                if amt > Decimal("0"):
                    gl_lines.append(
                        VoucherLineInput(
                            ledger_id=lid,
                            debit_amount=Decimal("0") if is_debit_note else amt,
                            credit_amount=amt if is_debit_note else Decimal("0"),
                        )
                    )

            if itc_eligible and tax_sum > Decimal("0"):
                for tax_amt, lid_opt, label in (
                    (invoice.cgst_total, settings.input_cgst_ledger_id, "Input CGST Ledger"),
                    (invoice.sgst_total, settings.input_sgst_ledger_id, "Input SGST Ledger"),
                    (invoice.igst_total, settings.input_igst_ledger_id, "Input IGST Ledger"),
                    (invoice.cess_total, settings.input_cess_ledger_id, "Input Cess Ledger"),
                ):
                    if tax_amt > Decimal("0"):
                        gl_lines.append(
                            VoucherLineInput(
                                ledger_id=_require_ledger_id(lid_opt, label),
                                debit_amount=Decimal("0") if is_debit_note else tax_amt,
                                credit_amount=tax_amt if is_debit_note else Decimal("0"),
                            )
                        )

            if invoice.is_reverse_charge and tax_sum > Decimal("0"):
                for tax_amt, lid_opt, label in (
                    (invoice.cgst_total, settings.rcm_cgst_payable_ledger_id, "RCM CGST Payable Ledger"),
                    (invoice.sgst_total, settings.rcm_sgst_payable_ledger_id, "RCM SGST Payable Ledger"),
                    (invoice.igst_total, settings.rcm_igst_payable_ledger_id, "RCM IGST Payable Ledger"),
                    (invoice.cess_total, settings.rcm_cess_payable_ledger_id, "RCM Cess Payable Ledger"),
                ):
                    if tax_amt > Decimal("0"):
                        gl_lines.append(
                            VoucherLineInput(
                                ledger_id=_require_ledger_id(lid_opt, label),
                                debit_amount=tax_amt if is_debit_note else Decimal("0"),
                                credit_amount=Decimal("0") if is_debit_note else tax_amt,
                            )
                        )

        if invoice.round_off_amount != Decimal("0"):
            ro_lid = _require_ledger_id(settings.round_off_ledger_id, "Round-Off Ledger")
            ro_abs = abs(invoice.round_off_amount)
            # For Sales Invoice: positive round_off increases grand_total (Dr Party), so Cr Round-off
            if is_sales_side:
                is_credit_ro = (invoice.round_off_amount > 0) ^ is_credit_note
            else:
                # For Purchase Bill: positive round_off increases grand_total (Cr Party), so Dr Round-off
                is_credit_ro = (invoice.round_off_amount < 0) ^ is_debit_note
            gl_lines.append(
                VoucherLineInput(
                    ledger_id=ro_lid,
                    debit_amount=Decimal("0") if is_credit_ro else ro_abs,
                    credit_amount=ro_abs if is_credit_ro else Decimal("0"),
                )
            )

        from app.modules.inventory.service import apply_gst_invoice_inventory_movements

        inv_gl_lines = apply_gst_invoice_inventory_movements(
            db,
            ctx=ctx,
            company=company,
            invoice=invoice,
            doc_number=doc_number,
        )
        gl_lines.extend(inv_gl_lines)

        draft_voucher = create_draft_voucher(
            db,
            ctx=ctx,
            company=company,
            payload=VoucherCreateRequest(
                financial_year_id=fy.id,
                branch_id=invoice.branch_id,
                voucher_type=DOC_TYPE_TO_VOUCHER_TYPE[invoice.document_type],  # type: ignore[arg-type]
                voucher_date=invoice.document_date,
                posting_date=invoice.document_date,
                currency_code=invoice.currency_code,
                exchange_rate=invoice.exchange_rate,
                reference_number=doc_number,
                reference_date=invoice.document_date,
                narration=f"GST {invoice.document_type} {doc_number} — {invoice.party.legal_name}",
                lines=gl_lines,
            ),
            request_id=request_id,
            ip_address=ip_address,
            auto_commit=False,
        )
        posted_voucher = post_voucher(
            db,
            ctx=ctx,
            company=company,
            voucher_id=draft_voucher.id,
            idempotency_key=f"gst-post-{invoice.id}",
            request_id=request_id,
            ip_address=ip_address,
            auto_commit=False,
        )

        invoice.document_number = doc_number
        invoice.status = "POSTED"
        invoice.voucher_id = posted_voucher.id
        invoice.posted_at = utcnow()
        invoice.posted_by_user_id = ctx.user.id
        invoice.version += 1

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="gst.invoice.posted",
            entity_type="gst_invoice",
            entity_id=str(invoice.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={
                "document_number": doc_number,
                "voucher_number": posted_voucher.voucher_number,
                "grand_total": str(invoice.grand_total),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _load_invoice(db, organization_id=ctx.organization.id, company_id=company.id, invoice_id=invoice_id)


def get_gstr1_summary(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    from_date: date,
    to_date: date,
    b2cl_threshold: Decimal = Decimal("250000"),
) -> Gstr1SummaryResponse:
    """Prepare GSTR-1 tables from posted Sales Invoices and Credit Notes, reconciled to GL."""
    docs = list(
        db.scalars(
            select(GstInvoice)
            .options(joinedload(GstInvoice.party), joinedload(GstInvoice.lines))
            .where(
                GstInvoice.organization_id == ctx.organization.id,
                GstInvoice.company_id == company.id,
                GstInvoice.status == "POSTED",
                GstInvoice.document_type.in_(("SALES_INVOICE", "CREDIT_NOTE")),
                GstInvoice.document_date >= from_date,
                GstInvoice.document_date <= to_date,
            )
            .order_by(asc(GstInvoice.document_date), asc(GstInvoice.document_number))
        )
        .unique()
        .all()
    )

    b2b: list[dict[str, Any]] = []
    b2cl: list[dict[str, Any]] = []
    b2cs: list[dict[str, Any]] = []
    cdnr: list[dict[str, Any]] = []
    hsn_agg: dict[tuple[str, str], dict[str, Any]] = {}

    tot_taxable = Decimal("0.0000")
    tot_tax = Decimal("0.0000")

    for doc in docs:
        sign = Decimal("-1") if doc.document_type == "CREDIT_NOTE" else Decimal("1")
        doc_tax = doc.cgst_total + doc.sgst_total + doc.igst_total + doc.cess_total
        tot_taxable += doc.taxable_value * sign
        tot_tax += doc_tax * sign

        entry = {
            "document_number": doc.document_number,
            "document_date": doc.document_date.isoformat(),
            "party_gstin": doc.party.gstin,
            "party_name": doc.party.legal_name,
            "place_of_supply": doc.place_of_supply_state_code,
            "supply_scope": doc.supply_scope,
            "reverse_charge": doc.is_reverse_charge,
            "taxable_value": str(doc.taxable_value),
            "cgst": str(doc.cgst_total),
            "sgst": str(doc.sgst_total),
            "igst": str(doc.igst_total),
            "cess": str(doc.cess_total),
            "grand_total": str(doc.grand_total),
        }
        if doc.document_type == "CREDIT_NOTE":
            cdnr.append(entry)
        elif doc.party.gstin:
            b2b.append(entry)
        elif doc.supply_scope == "INTER_STATE" and doc.grand_total > b2cl_threshold:
            b2cl.append(entry)
        else:
            b2cs.append(entry)

        for l in doc.lines:
            key = (l.hsn_sac_code or "UNSPECIFIED", l.uqc)
            if key not in hsn_agg:
                hsn_agg[key] = {
                    "hsn_sac": key[0],
                    "uqc": key[1],
                    "quantity": Decimal("0.0000"),
                    "taxable_value": Decimal("0.0000"),
                    "cgst": Decimal("0.0000"),
                    "sgst": Decimal("0.0000"),
                    "igst": Decimal("0.0000"),
                    "cess": Decimal("0.0000"),
                }
            hsn_agg[key]["quantity"] += l.quantity * sign
            hsn_agg[key]["taxable_value"] += l.taxable_value * sign
            hsn_agg[key]["cgst"] += l.cgst_amount * sign
            hsn_agg[key]["sgst"] += l.sgst_amount * sign
            hsn_agg[key]["igst"] += l.igst_amount * sign
            hsn_agg[key]["cess"] += l.cess_amount * sign

    hsn_summary = [
        {k: (str(v) if isinstance(v, Decimal) else v) for k, v in item.items()}
        for item in hsn_agg.values()
    ]

    # Reconcile outward tax against GL vouchers linked to these GST documents
    settings = get_or_init_gst_settings(db, organization_id=ctx.organization.id, company=company)
    output_tax_lids = [
        lid
        for lid in (
            settings.output_cgst_ledger_id,
            settings.output_sgst_ledger_id,
            settings.output_igst_ledger_id,
            settings.output_cess_ledger_id,
        )
        if lid is not None
    ]
    voucher_ids = [d.voucher_id for d in docs if d.voucher_id is not None]
    gl_tax = Decimal("0.0000")
    if output_tax_lids and voucher_ids:
        row = db.execute(
            select(
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
            ).where(
                JournalEntry.company_id == company.id,
                JournalEntry.voucher_id.in_(voucher_ids),
                JournalEntry.ledger_id.in_(output_tax_lids),
            )
        ).one()
        gl_tax = _q4(Decimal(str(row[0]))) - _q4(Decimal(str(row[1])))

    rcm_sales_tax = sum(
        (
            (d.cgst_total + d.sgst_total + d.igst_total + d.cess_total)
            * (Decimal("-1") if d.document_type == "CREDIT_NOTE" else Decimal("1"))
            for d in docs
            if d.is_reverse_charge
        ),
        Decimal("0.0000"),
    )
    expected_gl_tax = tot_tax - rcm_sales_tax
    diff = abs(expected_gl_tax - gl_tax)

    return Gstr1SummaryResponse(
        company_id=company.id,
        from_date=from_date,
        to_date=to_date,
        b2b=b2b,
        b2cl=b2cl,
        b2cs=b2cs,
        cdnr=cdnr,
        hsn_summary=hsn_summary,
        total_taxable_value=str(tot_taxable),
        total_tax=str(tot_tax),
        gl_reconciled=(diff == Decimal("0.0000")),
        gl_difference=str(diff),
        compliance_notice=COMPLIANCE_VERIFICATION_NOTICE,
    )


def get_gstr3b_summary(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    from_date: date,
    to_date: date,
) -> Gstr3bSummaryResponse:
    """Compute GSTR-3B working summary across outward supplies, RCM, and ITC."""
    docs = list(
        db.scalars(
            select(GstInvoice)
            .options(joinedload(GstInvoice.lines))
            .where(
                GstInvoice.organization_id == ctx.organization.id,
                GstInvoice.company_id == company.id,
                GstInvoice.status == "POSTED",
                GstInvoice.document_date >= from_date,
                GstInvoice.document_date <= to_date,
            )
        )
        .unique()
        .all()
    )

    out_taxable: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    in_rcm: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    exempt_nil = Decimal("0.0000")
    itc_elig: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    itc_inelig: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))

    for doc in docs:
        if doc.document_type in ("SALES_INVOICE", "CREDIT_NOTE"):
            sign = Decimal("-1") if doc.document_type == "CREDIT_NOTE" else Decimal("1")
            for l in doc.lines:
                if l.taxability != "TAXABLE":
                    exempt_nil += l.taxable_value * sign
                else:
                    out_taxable["taxable_value"] += l.taxable_value * sign
                    out_taxable["cgst"] += l.cgst_amount * sign
                    out_taxable["sgst"] += l.sgst_amount * sign
                    out_taxable["igst"] += l.igst_amount * sign
                    out_taxable["cess"] += l.cess_amount * sign
        else:
            sign = Decimal("-1") if doc.document_type == "DEBIT_NOTE" else Decimal("1")
            if doc.is_reverse_charge:
                in_rcm["taxable_value"] += doc.taxable_value * sign
                in_rcm["cgst"] += doc.cgst_total * sign
                in_rcm["sgst"] += doc.sgst_total * sign
                in_rcm["igst"] += doc.igst_total * sign
                in_rcm["cess"] += doc.cess_total * sign

            bucket = itc_elig if doc.itc_eligibility == "ELIGIBLE" else itc_inelig
            bucket["cgst"] += doc.cgst_total * sign
            bucket["sgst"] += doc.sgst_total * sign
            bucket["igst"] += doc.igst_total * sign
            bucket["cess"] += doc.cess_total * sign

    net_working = {
        k: str(max(Decimal("0.0000"), out_taxable[k] + in_rcm[k] - itc_elig[k]))
        for k in ("cgst", "sgst", "igst", "cess")
    }
    return Gstr3bSummaryResponse(
        company_id=company.id,
        from_date=from_date,
        to_date=to_date,
        table_3_1_a_outward_taxable={k: str(out_taxable[k]) for k in ("taxable_value", "cgst", "sgst", "igst", "cess")},
        table_3_1_d_inward_rcm={k: str(in_rcm[k]) for k in ("taxable_value", "cgst", "sgst", "igst", "cess")},
        table_3_1_e_exempt_nil_non_gst=str(exempt_nil),
        table_4_itc_eligible={k: str(itc_elig[k]) for k in ("cgst", "sgst", "igst", "cess")},
        table_4_itc_ineligible={k: str(itc_inelig[k]) for k in ("cgst", "sgst", "igst", "cess")},
        net_tax_payable_working=net_working,
        compliance_notice=COMPLIANCE_VERIFICATION_NOTICE,
    )


def run_gst_reconciliation(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    from_date: date,
    to_date: date,
    portal_rows: list[GstReconciliationInputRow],
) -> list[GstReconciliationRecord]:
    """Reconcile imported GSTR-2B/2A counterparty rows against posted purchase bills."""
    books_docs = list(
        db.scalars(
            select(GstInvoice)
            .options(joinedload(GstInvoice.party))
            .where(
                GstInvoice.organization_id == ctx.organization.id,
                GstInvoice.company_id == company.id,
                GstInvoice.status == "POSTED",
                GstInvoice.document_type.in_(("PURCHASE_BILL", "DEBIT_NOTE")),
                GstInvoice.document_date >= from_date,
                GstInvoice.document_date <= to_date,
            )
        ).all()
    )

    books_by_key: dict[tuple[str, str], GstInvoice] = {}
    for doc in books_docs:
        gstin = (doc.party.gstin or "").strip().upper()
        doc_no = (doc.supplier_invoice_number or doc.document_number or "").strip().upper()
        if gstin and doc_no:
            books_by_key[(gstin, doc_no)] = doc

    matched_book_ids: set[uuid.UUID] = set()
    results: list[GstReconciliationRecord] = []

    for row in portal_rows:
        gstin = row.counterparty_gstin.strip().upper()
        doc_no = row.document_number.strip().upper()
        p_taxable = _q4(row.taxable_value)
        p_tax = _q4(row.tax_total)

        book_doc = books_by_key.get((gstin, doc_no))
        if book_doc is None:
            rec = GstReconciliationRecord(
                organization_id=ctx.organization.id,
                company_id=company.id,
                counterparty_gstin=gstin,
                document_number=doc_no,
                document_date=row.document_date,
                portal_taxable_value=p_taxable,
                portal_tax_total=p_tax,
                books_taxable_value=Decimal("0.0000"),
                books_tax_total=Decimal("0.0000"),
                variance_amount=p_taxable + p_tax,
                match_status="MISSING_IN_BOOKS",
                matched_invoice_id=None,
            )
        else:
            matched_book_ids.add(book_doc.id)
            b_taxable = book_doc.taxable_value
            b_tax = book_doc.cgst_total + book_doc.sgst_total + book_doc.igst_total + book_doc.cess_total
            variance = abs((p_taxable + p_tax) - (b_taxable + b_tax))
            match_status = "MATCHED" if variance <= Decimal("1.0000") else "VALUE_MISMATCH"
            rec = GstReconciliationRecord(
                organization_id=ctx.organization.id,
                company_id=company.id,
                counterparty_gstin=gstin,
                document_number=doc_no,
                document_date=row.document_date,
                portal_taxable_value=p_taxable,
                portal_tax_total=p_tax,
                books_taxable_value=b_taxable,
                books_tax_total=b_tax,
                variance_amount=variance,
                match_status=match_status,
                matched_invoice_id=book_doc.id,
            )
        db.add(rec)
        results.append(rec)

    for book_doc in books_docs:
        if book_doc.id in matched_book_ids:
            continue
        b_tax = book_doc.cgst_total + book_doc.sgst_total + book_doc.igst_total + book_doc.cess_total
        rec = GstReconciliationRecord(
            organization_id=ctx.organization.id,
            company_id=company.id,
            counterparty_gstin=book_doc.party.gstin or "UNREGISTERED",
            document_number=book_doc.supplier_invoice_number or book_doc.document_number or "",
            document_date=book_doc.document_date,
            portal_taxable_value=Decimal("0.0000"),
            portal_tax_total=Decimal("0.0000"),
            books_taxable_value=book_doc.taxable_value,
            books_tax_total=b_tax,
            variance_amount=book_doc.taxable_value + b_tax,
            match_status="MISSING_IN_PORTAL",
            matched_invoice_id=book_doc.id,
        )
        db.add(rec)
        results.append(rec)

    db.commit()
    for r in results:
        db.refresh(r)
    return results
