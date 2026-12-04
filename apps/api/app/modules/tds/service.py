"""Business logic for configurable Indian TDS/TCS, Thresholds, Challans, GL & Returns."""

import re
import uuid
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import status
from sqlalchemy import asc, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.modules.companies.models import Company, FinancialYear
from app.modules.gst.models import GstInvoice
from app.modules.ledger.models import JournalEntry
from app.modules.ledger.schemas import VoucherCreateRequest, VoucherLineInput
from app.modules.ledger.service import create_draft_voucher, post_voucher, reverse_voucher
from app.modules.masters.models import Ledger, LedgerOpeningBalance
from app.modules.tds.models import (
    TdsChallan,
    TdsChallanAllocation,
    TdsCompanySettings,
    TdsDocumentSequence,
    TdsParty,
    TdsSectionRule,
    TdsTransaction,
)
from app.modules.tds.schemas import (
    TdsCalculatePreviewRequest,
    TdsCalculationPreviewResponse,
    TdsChallanCreateRequest,
    TdsPartyCreateRequest,
    TdsReturnSummaryResponse,
    TdsSectionRuleCreateRequest,
    TdsSettingsUpsertRequest,
    TdsTransactionCreateRequest,
)
from app.modules.tds.validators import resolve_indian_quarter

TDS_COMPLIANCE_NOTICE = (
    "TDS/TCS section rates, surcharge/cess slabs, quarterly thresholds, and Form 26Q/27Q/27EQ/16A/27D "
    "working summaries reflect user-configured versioned rules and must be verified against current official "
    "Income Tax Act / Finance Act provisions and CBDT circulars prior to filing. Authorized TIN-NSDL / TRACES "
    "credentials and official FVU validation are required for live government submission."
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _q_rupee(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP).quantize(Decimal("0.0001"))


def _is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


def _fy_tag(fy: FinancialYear) -> str:
    years = re.findall(r"\d{4}", fy.label)
    if len(years) >= 2:
        return f"{years[0][-2:]}-{years[1][-2:]}"
    return f"{fy.start_date.strftime('%y')}-{fy.end_date.strftime('%y')}"


def _validate_ledger(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    ledger_id: uuid.UUID | None,
    label: str,
) -> Ledger | None:
    if ledger_id is None:
        return None
    led = db.scalar(
        select(Ledger).where(
            Ledger.id == ledger_id,
            Ledger.organization_id == organization_id,
            Ledger.company_id == company_id,
            Ledger.status == "ACTIVE",
        )
    )
    if led is None:
        raise AppError(
            code="LEDGER_NOT_FOUND",
            message=f"Configured ledger for '{label}' not found or inactive.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return led


def _resolve_fy(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company: Company,
    financial_year_id: uuid.UUID | None,
    session_fy_id: uuid.UUID | None,
    txn_date: date,
) -> FinancialYear:
    target_id = financial_year_id or session_fy_id
    if target_id is not None:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.id == target_id,
                FinancialYear.organization_id == organization_id,
                FinancialYear.company_id == company.id,
            )
        )
        if fy is None:
            raise AppError(code="FINANCIAL_YEAR_NOT_FOUND", message="Financial year not found.", status_code=404)
        return fy

    fy = db.scalar(
        select(FinancialYear).where(
            FinancialYear.organization_id == organization_id,
            FinancialYear.company_id == company.id,
            FinancialYear.start_date <= txn_date,
            FinancialYear.end_date >= txn_date,
        )
    )
    if fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message=f"No financial year covers date {txn_date.isoformat()}.",
            status_code=422,
        )
    return fy


def _allocate_tds_doc_number(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    fy: FinancialYear,
    doc_type: str,
) -> str:
    prefix = {"TDS_DEDUCTION": "TDS", "TCS_COLLECTION": "TCS", "CHALLAN": "CHLN"}.get(doc_type, "TAX")
    if _is_postgres(db):
        db.execute(
            pg_insert(TdsDocumentSequence)
            .values(
                id=uuid.uuid4(),
                organization_id=organization_id,
                company_id=company_id,
                financial_year_id=fy.id,
                doc_type=doc_type,
                prefix=prefix,
                next_number=1,
                padding=5,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
            .on_conflict_do_nothing(
                index_elements=["company_id", "financial_year_id", "doc_type"]
            )
        )
        seq = db.scalar(
            select(TdsDocumentSequence)
            .where(
                TdsDocumentSequence.company_id == company_id,
                TdsDocumentSequence.financial_year_id == fy.id,
                TdsDocumentSequence.doc_type == doc_type,
            )
            .with_for_update()
        )
    else:
        seq = db.scalar(
            select(TdsDocumentSequence).where(
                TdsDocumentSequence.company_id == company_id,
                TdsDocumentSequence.financial_year_id == fy.id,
                TdsDocumentSequence.doc_type == doc_type,
            )
        )
        if seq is None:
            seq = TdsDocumentSequence(
                organization_id=organization_id,
                company_id=company_id,
                financial_year_id=fy.id,
                doc_type=doc_type,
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


def get_or_init_tds_settings(
    db: Session, *, organization_id: uuid.UUID, company: Company
) -> TdsCompanySettings:
    settings = db.scalar(
        select(TdsCompanySettings).where(
            TdsCompanySettings.organization_id == organization_id,
            TdsCompanySettings.company_id == company.id,
        )
    )
    if settings is None:
        settings = TdsCompanySettings(
            organization_id=organization_id,
            company_id=company.id,
            pan=company.pan,
            state_code=company.state_code,
        )
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def upsert_tds_settings(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: TdsSettingsUpsertRequest,
    request_id: str | None,
    ip_address: str | None,
) -> TdsCompanySettings:
    for fname, lid in (
        ("default_tds_payable_ledger_id", payload.default_tds_payable_ledger_id),
        ("default_tcs_payable_ledger_id", payload.default_tcs_payable_ledger_id),
        ("default_interest_late_fee_ledger_id", payload.default_interest_late_fee_ledger_id),
    ):
        _validate_ledger(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            ledger_id=lid,
            label=fname,
        )

    settings = get_or_init_tds_settings(db, organization_id=ctx.organization.id, company=company)
    settings.tan = payload.tan
    settings.pan = payload.pan
    settings.deductor_category = payload.deductor_category
    settings.responsible_person_name = payload.responsible_person_name
    settings.responsible_person_designation = payload.responsible_person_designation
    settings.responsible_person_pan = payload.responsible_person_pan
    settings.responsible_person_email = payload.responsible_person_email
    settings.responsible_person_phone = payload.responsible_person_phone
    settings.state_code = payload.state_code
    settings.default_tds_payable_ledger_id = payload.default_tds_payable_ledger_id
    settings.default_tcs_payable_ledger_id = payload.default_tcs_payable_ledger_id
    settings.default_interest_late_fee_ledger_id = payload.default_interest_late_fee_ledger_id
    settings.verification_status = payload.verification_status
    settings.verified_by_note = payload.verified_by_note

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="tds.settings.updated",
        entity_type="tds_company_settings",
        entity_id=str(settings.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"tan": settings.tan, "verification_status": settings.verification_status},
    )
    db.commit()
    db.refresh(settings)
    return settings


def create_tds_party(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: TdsPartyCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> TdsParty:
    ledger = _validate_ledger(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        ledger_id=payload.ledger_id,
        label="ledger_id",
    )
    assert ledger is not None

    dup = db.scalar(
        select(TdsParty).where(
            TdsParty.company_id == company.id,
            (TdsParty.code == payload.code) | (TdsParty.ledger_id == payload.ledger_id),
        )
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_TDS_PARTY",
            message="TDS/TCS party code or linked ledger already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    party = TdsParty(
        organization_id=ctx.organization.id,
        company_id=company.id,
        ledger_id=ledger.id,
        party_role=payload.party_role,
        code=payload.code,
        legal_name=payload.legal_name.strip(),
        deductee_type=payload.deductee_type,
        residential_status=payload.residential_status,
        pan=payload.pan,
        pan_status=payload.pan_status or "NO_PAN_OR_INVALID",
        pan_aadhaar_linked=payload.pan_aadhaar_linked,
        lower_deduction_cert_no=payload.lower_deduction_cert_no,
        lower_deduction_rate=_q4(payload.lower_deduction_rate) if payload.lower_deduction_rate is not None else None,
        lower_cert_valid_from=payload.lower_cert_valid_from,
        lower_cert_valid_to=payload.lower_cert_valid_to,
        lower_cert_limit=_q4(payload.lower_cert_limit) if payload.lower_cert_limit is not None else None,
        email=payload.email,
        address=payload.address,
    )
    db.add(party)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="tds.party.created",
        entity_type="tds_party",
        entity_id=str(party.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": party.code, "pan_status": party.pan_status},
    )
    db.commit()
    return db.scalar(
        select(TdsParty).options(joinedload(TdsParty.ledger)).where(TdsParty.id == party.id)
    )  # type: ignore[return-value]


def create_tds_section_rule(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: TdsSectionRuleCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> TdsSectionRule:
    dup = db.scalar(
        select(TdsSectionRule).where(
            TdsSectionRule.company_id == company.id,
            TdsSectionRule.tax_type == payload.tax_type,
            TdsSectionRule.section_code == payload.section_code,
            TdsSectionRule.version == payload.version,
        )
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_TDS_RULE",
            message=f"{payload.tax_type} Section '{payload.section_code}' v{payload.version} already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )
    _validate_ledger(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        ledger_id=payload.liability_ledger_id,
        label="liability_ledger_id",
    )

    rule = TdsSectionRule(
        organization_id=ctx.organization.id,
        company_id=company.id,
        tax_type=payload.tax_type,
        section_code=payload.section_code,
        version=payload.version,
        return_form_type=payload.return_form_type,
        deductee_type=payload.deductee_type,
        nature_of_payment=payload.nature_of_payment.strip(),
        base_rate_percent=_q4(payload.base_rate_percent),
        surcharge_percent=_q4(payload.surcharge_percent),
        health_education_cess_percent=_q4(payload.health_education_cess_percent),
        higher_rate_no_pan_percent=(
            _q4(payload.higher_rate_no_pan_percent) if payload.higher_rate_no_pan_percent is not None else None
        ),
        single_txn_threshold=_q4(payload.single_txn_threshold),
        cumulative_fy_threshold=_q4(payload.cumulative_fy_threshold),
        threshold_mode=payload.threshold_mode,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        liability_ledger_id=payload.liability_ledger_id,
        official_reference=payload.official_reference,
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
        action="tds.rule.created",
        entity_type="tds_section_rule",
        entity_id=str(rule.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "section_code": rule.section_code,
            "version": rule.version,
            "verification_status": rule.verification_status,
        },
    )
    db.commit()
    db.refresh(rule)
    return rule


def calculate_withholding_preview(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: TdsCalculatePreviewRequest,
    financial_year_id: uuid.UUID | None = None,
) -> tuple[TdsCalculationPreviewResponse, TdsParty, TdsSectionRule, FinancialYear]:
    party = db.scalar(
        select(TdsParty)
        .options(joinedload(TdsParty.ledger))
        .where(
            TdsParty.id == payload.party_id,
            TdsParty.organization_id == ctx.organization.id,
            TdsParty.company_id == company.id,
            TdsParty.is_active.is_(True),
        )
    )
    if party is None:
        raise AppError(code="TDS_PARTY_NOT_FOUND", message="Deductee/Collectee master not found.", status_code=404)

    rule = db.scalar(
        select(TdsSectionRule).where(
            TdsSectionRule.id == payload.section_rule_id,
            TdsSectionRule.organization_id == ctx.organization.id,
            TdsSectionRule.company_id == company.id,
            TdsSectionRule.is_active.is_(True),
        )
    )
    if rule is None:
        raise AppError(code="TDS_RULE_NOT_FOUND", message="Section tax rule not found.", status_code=404)

    if payload.txn_date < rule.effective_from or (rule.effective_to is not None and payload.txn_date > rule.effective_to):
        raise AppError(
            code="RULE_NOT_EFFECTIVE_ON_DATE",
            message=f"Rule {rule.section_code} v{rule.version} is not effective on {payload.txn_date.isoformat()}.",
            status_code=422,
        )

    fy = _resolve_fy(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=financial_year_id,
        session_fy_id=ctx.financial_year.id if ctx.financial_year else None,
        txn_date=payload.txn_date,
    )
    if payload.txn_date < fy.start_date or payload.txn_date > fy.end_date:
        raise AppError(
            code="DATE_OUT_OF_PERIOD",
            message=f"Transaction date {payload.txn_date} is outside {fy.label}.",
            status_code=422,
        )

    # Prior posted non-reversed transactions in same FY + party + section_code
    prior_rows = list(
        db.scalars(
            select(TdsTransaction).where(
                TdsTransaction.company_id == company.id,
                TdsTransaction.financial_year_id == fy.id,
                TdsTransaction.party_id == party.id,
                TdsTransaction.section_code == rule.section_code,
                TdsTransaction.status != "REVERSED",
            )
        ).all()
    )
    ytd_prior = _q4(sum((r.gross_amount for r in prior_rows), Decimal("0.0000")))
    ytd_untaxed = _q4(
        sum((r.gross_amount for r in prior_rows if r.taxable_base_amount == Decimal("0.0000")), Decimal("0.0000"))
    )

    gross = _q4(payload.gross_amount)
    warnings: list[str] = []
    if rule.verification_status != "VERIFIED":
        warnings.append("RULE_PENDING_OFFICIAL_VERIFICATION")

    # 1. Threshold evaluation
    taxable_base = gross
    below_threshold = False
    if rule.threshold_mode == "SINGLE_OR_CUMULATIVE_WHOLE":
        cum_after = _q4(ytd_prior + gross)
        if gross < rule.single_txn_threshold and cum_after <= rule.cumulative_fy_threshold:
            taxable_base = Decimal("0.0000")
            below_threshold = True
        else:
            # First time cumulative/single threshold is crossed: include previously untaxed installments
            taxable_base = _q4(gross + ytd_untaxed)
    elif rule.threshold_mode == "CUMULATIVE_EXCESS_ONLY":
        prior_excess = max(Decimal("0.0000"), _q4(ytd_prior - rule.cumulative_fy_threshold))
        new_excess = max(Decimal("0.0000"), _q4(ytd_prior + gross - rule.cumulative_fy_threshold))
        taxable_base = _q4(new_excess - prior_excess)
        if taxable_base == Decimal("0.0000"):
            below_threshold = True

    # 2. Rate & Exception evaluation
    applied_rate = rule.base_rate_percent
    exception_type = "STANDARD_RATE"
    exception_notes: str | None = None

    has_valid_pan = bool(party.pan) and party.pan_status in ("VALID_FORMAT", "USER_VERIFIED")
    cert_valid = (
        bool(party.lower_deduction_cert_no)
        and party.lower_deduction_rate is not None
        and (party.lower_cert_valid_from is None or payload.txn_date >= party.lower_cert_valid_from)
        and (party.lower_cert_valid_to is None or payload.txn_date <= party.lower_cert_valid_to)
        and (party.lower_cert_limit is None or _q4(ytd_prior + gross) <= party.lower_cert_limit)
    )

    if below_threshold:
        exception_type = "BELOW_THRESHOLD"
        applied_rate = Decimal("0.0000")
        exception_notes = f"YTD {ytd_prior + gross} within configured threshold."
    elif payload.override_rate_percent is not None:
        applied_rate = _q4(payload.override_rate_percent)
        exception_type = "MANUAL_RATE_OVERRIDE"
        exception_notes = payload.override_reason or "Explicit manual rate override."
    elif cert_valid:
        assert party.lower_deduction_rate is not None
        applied_rate = _q4(party.lower_deduction_rate)
        exception_type = "LOWER_OR_NIL_CERT"
        exception_notes = f"Lower/Nil certificate {party.lower_deduction_cert_no} applied."
    elif not has_valid_pan:
        warnings.append(f"PAN_EXCEPTION:{party.pan_status}")
        if rule.higher_rate_no_pan_percent is not None:
            applied_rate = _q4(rule.higher_rate_no_pan_percent)
            exception_type = "NO_PAN_HIGHER_RATE"
            exception_notes = f"Higher configured rate applied due to {party.pan_status}."
        else:
            warnings.append("HIGHER_NO_PAN_RATE_NOT_CONFIGURED_ON_RULE")
            exception_type = "NO_PAN_WARNING"
            exception_notes = f"Party PAN status is {party.pan_status}; configure higher_rate_no_pan_percent if applicable."

    base_tax = _q4(taxable_base * applied_rate / Decimal("100"))
    surcharge = _q4(base_tax * rule.surcharge_percent / Decimal("100"))
    cess = _q4((base_tax + surcharge) * rule.health_education_cess_percent / Decimal("100"))
    raw_total = _q4(base_tax + surcharge + cess)
    total_tax = _q_rupee(raw_total) if payload.round_tax_to_rupee else _q4(_q2(raw_total))

    if rule.tax_type == "TDS":
        net_party = _q4(gross - total_tax)
    else:
        net_party = _q4(gross + total_tax)

    quarter = resolve_indian_quarter(payload.txn_date)
    preview = TdsCalculationPreviewResponse(
        tax_type=rule.tax_type,  # type: ignore[arg-type]
        section_code=rule.section_code,
        rule_version=rule.version,
        verification_status=rule.verification_status,
        official_reference=rule.official_reference,
        quarter=quarter,  # type: ignore[arg-type]
        gross_amount=str(gross),
        ytd_prior_gross=str(ytd_prior),
        taxable_base_amount=str(taxable_base),
        applied_rate_percent=str(applied_rate),
        base_tax_amount=str(base_tax),
        surcharge_amount=str(surcharge),
        cess_amount=str(cess),
        total_tax=str(total_tax),
        net_party_amount=str(net_party),
        applied_exception_type=exception_type,
        exception_notes=exception_notes,
        warnings=warnings,
    )
    return preview, party, rule, fy


def _resolve_liability_ledger_id(
    *, settings: TdsCompanySettings, rule: TdsSectionRule
) -> uuid.UUID:
    lid = rule.liability_ledger_id or (
        settings.default_tds_payable_ledger_id if rule.tax_type == "TDS" else settings.default_tcs_payable_ledger_id
    )
    if lid is None:
        raise AppError(
            code="TDS_LIABILITY_LEDGER_NOT_CONFIGURED",
            message=f"Configure default {rule.tax_type} Payable Ledger in TDS Settings or on Section {rule.section_code}.",
            status_code=422,
        )
    return lid


def create_tds_transaction(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: TdsTransactionCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> TdsTransaction:
    """Calculate, record, and atomically post GL voucher for a TDS Deduction or TCS Collection."""
    try:
        preview, party, rule, fy = calculate_withholding_preview(
            db,
            ctx=ctx,
            company=company,
            payload=TdsCalculatePreviewRequest(
                party_id=payload.party_id,
                section_rule_id=payload.section_rule_id,
                txn_date=payload.txn_date,
                gross_amount=payload.gross_amount,
                override_rate_percent=payload.override_rate_percent,
                override_reason=payload.override_reason,
                round_tax_to_rupee=payload.round_tax_to_rupee,
            ),
            financial_year_id=payload.financial_year_id,
        )
        if fy.status != "OPEN":
            raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"Financial year '{fy.label}' is {fy.status}.", status_code=409)

        if payload.source_gst_invoice_id is not None:
            inv = db.scalar(
                select(GstInvoice).where(
                    GstInvoice.id == payload.source_gst_invoice_id,
                    GstInvoice.company_id == company.id,
                )
            )
            if inv is None:
                raise AppError(code="GST_INVOICE_NOT_FOUND", message="Referenced GST document not found.", status_code=404)

        settings = get_or_init_tds_settings(db, organization_id=ctx.organization.id, company=company)
        liability_lid = _resolve_liability_ledger_id(settings=settings, rule=rule)

        if payload.posting_mode == "DEDUCT_WITH_EXPENSE":
            exp_led = _validate_ledger(
                db,
                organization_id=ctx.organization.id,
                company_id=company.id,
                ledger_id=payload.expense_or_income_ledger_id,
                label="expense_or_income_ledger_id",
            )
            if exp_led is None:
                raise AppError(
                    code="EXPENSE_OR_INCOME_LEDGER_REQUIRED",
                    message="DEDUCT_WITH_EXPENSE mode requires expense_or_income_ledger_id.",
                    status_code=422,
                )

        seq_type = "TDS_DEDUCTION" if rule.tax_type == "TDS" else "TCS_COLLECTION"
        ded_no = _allocate_tds_doc_number(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            fy=fy,
            doc_type=seq_type,
        )

        gross = Decimal(preview.gross_amount)
        tax_amt = Decimal(preview.total_tax)
        net_amt = Decimal(preview.net_party_amount)

        voucher_lines: list[VoucherLineInput] = []
        if payload.posting_mode == "DEDUCT_WITH_EXPENSE":
            assert payload.expense_or_income_ledger_id is not None
            if rule.tax_type == "TDS":
                voucher_lines.append(VoucherLineInput(ledger_id=payload.expense_or_income_ledger_id, debit_amount=gross, credit_amount=Decimal("0")))
                voucher_lines.append(VoucherLineInput(ledger_id=party.ledger_id, debit_amount=Decimal("0"), credit_amount=net_amt))
                if tax_amt > 0:
                    voucher_lines.append(VoucherLineInput(ledger_id=liability_lid, debit_amount=Decimal("0"), credit_amount=tax_amt))
            else:
                voucher_lines.append(VoucherLineInput(ledger_id=party.ledger_id, debit_amount=net_amt, credit_amount=Decimal("0")))
                voucher_lines.append(VoucherLineInput(ledger_id=payload.expense_or_income_ledger_id, debit_amount=Decimal("0"), credit_amount=gross))
                if tax_amt > 0:
                    voucher_lines.append(VoucherLineInput(ledger_id=liability_lid, debit_amount=Decimal("0"), credit_amount=tax_amt))
        elif payload.posting_mode == "RECLASSIFY_FROM_PARTY" and tax_amt > 0:
            # TDS: Dr Vendor Payable / Cr TDS Liability; TCS: Dr Customer Receivable / Cr TCS Liability
            voucher_lines.append(VoucherLineInput(ledger_id=party.ledger_id, debit_amount=tax_amt, credit_amount=Decimal("0")))
            voucher_lines.append(VoucherLineInput(ledger_id=liability_lid, debit_amount=Decimal("0"), credit_amount=tax_amt))

        voucher_id: uuid.UUID | None = None
        if len(voucher_lines) >= 2:
            draft_v = create_draft_voucher(
                db,
                ctx=ctx,
                company=company,
                payload=VoucherCreateRequest(
                    financial_year_id=fy.id,
                    voucher_type="JOURNAL",
                    voucher_date=payload.txn_date,
                    posting_date=payload.txn_date,
                    currency_code=company.base_currency,
                    exchange_rate=Decimal("1.000000"),
                    reference_number=ded_no,
                    reference_date=payload.txn_date,
                    narration=payload.narration or f"{rule.tax_type} {rule.section_code} {ded_no} — {party.legal_name}",
                    lines=voucher_lines,
                ),
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
            posted_v = post_voucher(
                db,
                ctx=ctx,
                company=company,
                voucher_id=draft_v.id,
                idempotency_key=f"tds-txn-{ded_no}",
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
            voucher_id = posted_v.id

        txn = TdsTransaction(
            organization_id=ctx.organization.id,
            company_id=company.id,
            financial_year_id=fy.id,
            deduction_number=ded_no,
            tax_type=rule.tax_type,
            section_rule_id=rule.id,
            section_code=rule.section_code,
            return_form_type=rule.return_form_type,
            party_id=party.id,
            txn_date=payload.txn_date,
            quarter=preview.quarter,
            gross_amount=gross,
            ytd_prior_gross=Decimal(preview.ytd_prior_gross),
            taxable_base_amount=Decimal(preview.taxable_base_amount),
            applied_rate_percent=Decimal(preview.applied_rate_percent),
            base_tax_amount=Decimal(preview.base_tax_amount),
            surcharge_amount=Decimal(preview.surcharge_amount),
            cess_amount=Decimal(preview.cess_amount),
            total_tax=tax_amt,
            net_party_amount=net_amt,
            deposited_amount=Decimal("0.0000"),
            posting_mode=payload.posting_mode,
            expense_or_income_ledger_id=payload.expense_or_income_ledger_id,
            liability_ledger_id=liability_lid,
            voucher_id=voucher_id,
            source_gst_invoice_id=payload.source_gst_invoice_id,
            applied_exception_type=preview.applied_exception_type,
            exception_notes=preview.exception_notes,
            status="DEPOSITED" if tax_amt == Decimal("0.0000") else "DEDUCTED",
            reference_number=payload.reference_number,
            narration=payload.narration,
            created_by_user_id=ctx.user.id,
        )
        db.add(txn)
        db.flush()

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="tds.transaction.recorded",
            entity_type="tds_transaction",
            entity_id=str(txn.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={
                "deduction_number": ded_no,
                "section_code": rule.section_code,
                "total_tax": str(tax_amt),
                "exception_type": preview.applied_exception_type,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return db.scalar(
        select(TdsTransaction)
        .options(joinedload(TdsTransaction.party), joinedload(TdsTransaction.section_rule))
        .where(TdsTransaction.id == txn.id)
    )  # type: ignore[return-value]


def reverse_tds_transaction(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    transaction_id: uuid.UUID,
    reason: str,
    request_id: str | None,
    ip_address: str | None,
) -> TdsTransaction:
    try:
        txn = db.scalar(
            select(TdsTransaction)
            .options(joinedload(TdsTransaction.party))
            .where(
                TdsTransaction.id == transaction_id,
                TdsTransaction.organization_id == ctx.organization.id,
                TdsTransaction.company_id == company.id,
            )
        )
        if txn is None:
            raise AppError(code="TDS_TRANSACTION_NOT_FOUND", message="TDS/TCS transaction not found.", status_code=404)
        if txn.status == "REVERSED":
            raise AppError(code="ALREADY_REVERSED", message="Transaction is already reversed.", status_code=409)
        if txn.deposited_amount > Decimal("0.0000"):
            raise AppError(
                code="CHALLAN_ALLOCATED",
                message="Cannot reverse a deduction that has allocated challan deposits.",
                status_code=409,
            )

        if txn.voucher_id is not None:
            reverse_voucher(
                db,
                ctx=ctx,
                company=company,
                voucher_id=txn.voucher_id,
                reason=f"TDS/TCS Reversal {txn.deduction_number}: {reason}",
                reversal_date=txn.txn_date,
                idempotency_key=f"tds-rev-{txn.id}",
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
        txn.status = "REVERSED"
        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="tds.transaction.reversed",
            entity_type="tds_transaction",
            entity_id=str(txn.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"deduction_number": txn.deduction_number, "reason": reason},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(txn)
    return txn


def create_and_pay_challan(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: TdsChallanCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> TdsChallan:
    """Record a TDS/TCS deposit challan allocating deducted entries and optionally posting GL Payment voucher."""
    try:
        fy = _resolve_fy(
            db,
            organization_id=ctx.organization.id,
            company=company,
            financial_year_id=payload.financial_year_id,
            session_fy_id=ctx.financial_year.id if ctx.financial_year else None,
            txn_date=payload.deposit_date,
        )
        if fy.status != "OPEN":
            raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"Financial year '{fy.label}' is {fy.status}.", status_code=409)

        bank_led = _validate_ledger(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            ledger_id=payload.bank_ledger_id,
            label="bank_ledger_id",
        )
        assert bank_led is not None
        if bank_led.ledger_type not in ("BANK", "CASH"):
            raise AppError(code="INVALID_BANK_LEDGER", message="Challan payment ledger must be BANK or CASH.", status_code=422)

        settings = get_or_init_tds_settings(db, organization_id=ctx.organization.id, company=company)
        liab_lid = payload.liability_ledger_id or (
            settings.default_tds_payable_ledger_id if payload.tax_type == "TDS" else settings.default_tcs_payable_ledger_id
        )
        if liab_lid is None:
            raise AppError(code="TDS_LIABILITY_LEDGER_NOT_CONFIGURED", message="Configure default TDS/TCS liability ledger.", status_code=422)
        _validate_ledger(db, organization_id=ctx.organization.id, company_id=company.id, ledger_id=liab_lid, label="liability_ledger_id")

        int_amt = _q4(payload.interest_amount)
        fee_amt = _q4(payload.late_fee_amount)
        pen_amt = _q4(payload.penalty_amount)
        fee_sum = _q4(int_amt + fee_amt + pen_amt)
        if fee_sum > 0 and settings.default_interest_late_fee_ledger_id is None:
            raise AppError(
                code="INTEREST_LEDGER_NOT_CONFIGURED",
                message="Configure Default Interest/Late Fee Ledger in TDS Settings before paying challan fees.",
                status_code=422,
            )

        tax_sum = Decimal("0.0000")
        alloc_rows: list[TdsChallanAllocation] = []
        seen_txns: set[uuid.UUID] = set()

        for alloc in payload.allocations:
            if alloc.tds_transaction_id in seen_txns:
                raise AppError(code="DUPLICATE_ALLOCATION", message="Duplicate transaction in challan allocations.", status_code=422)
            seen_txns.add(alloc.tds_transaction_id)

            txn = db.scalar(
                select(TdsTransaction).where(
                    TdsTransaction.id == alloc.tds_transaction_id,
                    TdsTransaction.company_id == company.id,
                )
            )
            if txn is None or txn.status == "REVERSED":
                raise AppError(code="TDS_TRANSACTION_NOT_FOUND", message="Allocated TDS/TCS transaction not found or reversed.", status_code=404)
            if txn.tax_type != payload.tax_type:
                raise AppError(code="TAX_TYPE_MISMATCH", message="Allocated transaction tax type does not match challan tax_type.", status_code=422)

            pending = _q4(txn.total_tax - txn.deposited_amount)
            alloc_amt = _q4(alloc.allocated_amount)
            if alloc_amt > pending:
                raise AppError(
                    code="ALLOCATION_EXCEEDS_PENDING_TAX",
                    message=f"Allocation {alloc_amt} exceeds pending tax {pending} on {txn.deduction_number}.",
                    status_code=422,
                )

            txn.deposited_amount = _q4(txn.deposited_amount + alloc_amt)
            txn.status = "DEPOSITED" if (txn.deposited_amount == txn.total_tax and payload.pay_immediately) else "CHALLAN_ALLOCATED"
            tax_sum = _q4(tax_sum + alloc_amt)
            alloc_rows.append(
                TdsChallanAllocation(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    tds_transaction_id=txn.id,
                    allocated_amount=alloc_amt,
                )
            )

        total_amt = _q4(tax_sum + fee_sum)
        challan_no = _allocate_tds_doc_number(
            db, organization_id=ctx.organization.id, company_id=company.id, fy=fy, doc_type="CHALLAN"
        )
        quarter = resolve_indian_quarter(payload.deposit_date)

        voucher_id: uuid.UUID | None = None
        if payload.pay_immediately and total_amt > 0:
            vlines: list[VoucherLineInput] = [
                VoucherLineInput(ledger_id=liab_lid, debit_amount=tax_sum, credit_amount=Decimal("0")),
            ]
            if fee_sum > 0:
                assert settings.default_interest_late_fee_ledger_id is not None
                vlines.append(
                    VoucherLineInput(ledger_id=settings.default_interest_late_fee_ledger_id, debit_amount=fee_sum, credit_amount=Decimal("0"))
                )
            vlines.append(
                VoucherLineInput(
                    ledger_id=bank_led.id,
                    debit_amount=Decimal("0"),
                    credit_amount=total_amt,
                    party_reference=f"BSR:{payload.bsr_code}/CIN:{payload.challan_serial_no}",
                )
            )
            draft_v = create_draft_voucher(
                db,
                ctx=ctx,
                company=company,
                payload=VoucherCreateRequest(
                    financial_year_id=fy.id,
                    voucher_type="PAYMENT",
                    voucher_date=payload.deposit_date,
                    posting_date=payload.deposit_date,
                    currency_code=company.base_currency,
                    exchange_rate=Decimal("1.000000"),
                    reference_number=challan_no,
                    reference_date=payload.deposit_date,
                    narration=f"{payload.tax_type} Challan {challan_no} Sec {payload.section_code} BSR {payload.bsr_code}",
                    lines=vlines,
                ),
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
            posted_v = post_voucher(
                db,
                ctx=ctx,
                company=company,
                voucher_id=draft_v.id,
                idempotency_key=f"tds-chln-{challan_no}",
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
            voucher_id = posted_v.id

        challan = TdsChallan(
            organization_id=ctx.organization.id,
            company_id=company.id,
            financial_year_id=fy.id,
            challan_number=challan_no,
            tax_type=payload.tax_type,
            section_code=payload.section_code,
            quarter=quarter,
            bsr_code=payload.bsr_code,
            challan_serial_no=payload.challan_serial_no.strip(),
            deposit_date=payload.deposit_date,
            minor_head_code=payload.minor_head_code,
            bank_ledger_id=bank_led.id,
            liability_ledger_id=liab_lid,
            tax_amount=tax_sum,
            interest_amount=int_amt,
            late_fee_amount=fee_amt,
            penalty_amount=pen_amt,
            total_amount=total_amt,
            status="PAID" if payload.pay_immediately else "DRAFT",
            voucher_id=voucher_id,
            paid_at=utcnow() if payload.pay_immediately else None,
            notes=payload.notes,
            allocations=alloc_rows,
        )
        db.add(challan)
        db.flush()

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="tds.challan.recorded",
            entity_type="tds_challan",
            entity_id=str(challan.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"challan_number": challan_no, "bsr_code": challan.bsr_code, "total_amount": str(total_amt)},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return db.scalar(
        select(TdsChallan)
        .options(joinedload(TdsChallan.allocations).joinedload(TdsChallanAllocation.tds_transaction).joinedload(TdsTransaction.party))
        .where(TdsChallan.id == challan.id)
    )  # type: ignore[return-value]


def get_tds_return_summary(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID,
    quarter: str,
    form_type: str,
) -> TdsReturnSummaryResponse:
    """Prepare Form 26Q/27Q/27EQ return data, certificate status, exceptions & GL reconciliation."""
    fy = db.scalar(
        select(FinancialYear).where(
            FinancialYear.id == financial_year_id,
            FinancialYear.organization_id == ctx.organization.id,
            FinancialYear.company_id == company.id,
        )
    )
    if fy is None:
        raise AppError(code="FINANCIAL_YEAR_NOT_FOUND", message="Financial year not found.", status_code=404)

    settings = get_or_init_tds_settings(db, organization_id=ctx.organization.id, company=company)
    tax_type = "TCS" if form_type == "27EQ" else "TDS"

    txns = list(
        db.scalars(
            select(TdsTransaction)
            .options(joinedload(TdsTransaction.party), joinedload(TdsTransaction.section_rule))
            .where(
                TdsTransaction.company_id == company.id,
                TdsTransaction.financial_year_id == fy.id,
                TdsTransaction.quarter == quarter,
                TdsTransaction.return_form_type == form_type,
                TdsTransaction.status != "REVERSED",
            )
            .order_by(asc(TdsTransaction.txn_date), asc(TdsTransaction.deduction_number))
        ).all()
    )

    allocs_by_txn: dict[uuid.UUID, list[tuple[TdsChallanAllocation, TdsChallan]]] = defaultdict(list)
    if txns:
        rows = db.execute(
            select(TdsChallanAllocation, TdsChallan)
            .join(TdsChallan, TdsChallanAllocation.challan_id == TdsChallan.id)
            .where(TdsChallanAllocation.tds_transaction_id.in_([t.id for t in txns]))
        ).all()
        for a, ch in rows:
            allocs_by_txn[a.tds_transaction_id].append((a, ch))

    deductee_rows: list[dict[str, object]] = []
    exceptions: list[dict[str, str]] = []
    tot_gross = Decimal("0.0000")
    tot_ded = Decimal("0.0000")
    tot_dep = Decimal("0.0000")

    for t in txns:
        tot_gross = _q4(tot_gross + t.gross_amount)
        tot_ded = _q4(tot_ded + t.total_tax)
        tot_dep = _q4(tot_dep + t.deposited_amount)

        ch_list = allocs_by_txn.get(t.id, [])
        challan_refs = [f"{ch.challan_number} (BSR:{ch.bsr_code}/CIN:{ch.challan_serial_no})" for _, ch in ch_list if ch.status == "PAID"]
        deductee_rows.append(
            {
                "deduction_number": t.deduction_number,
                "txn_date": t.txn_date.isoformat(),
                "party_code": t.party.code,
                "party_name": t.party.legal_name,
                "party_pan": t.party.pan,
                "pan_status": t.party.pan_status,
                "section_code": t.section_code,
                "gross_amount": str(t.gross_amount),
                "taxable_base": str(t.taxable_base_amount),
                "applied_rate_percent": str(t.applied_rate_percent),
                "total_tax": str(t.total_tax),
                "deposited_amount": str(t.deposited_amount),
                "exception_type": t.applied_exception_type,
                "status": t.status,
                "challan_refs": challan_refs,
                "certificate_ready": (t.total_tax == t.deposited_amount and len(challan_refs) > 0 and bool(t.party.pan)),
            }
        )

        if not t.party.pan or t.party.pan_status in ("NO_PAN_OR_INVALID", "INOPERATIVE_PAN"):
            exceptions.append(
                {
                    "deduction_number": t.deduction_number,
                    "exception_code": f"PAN_{t.party.pan_status}",
                    "detail": f"{t.party.legal_name}: PAN status is {t.party.pan_status}. Certificate Form 16A/27D cannot issue cleanly without valid PAN.",
                }
            )
        if t.deposited_amount < t.total_tax:
            exceptions.append(
                {
                    "deduction_number": t.deduction_number,
                    "exception_code": "UNPAID_CHALLAN_BALANCE",
                    "detail": f"Pending government deposit: {_q4(t.total_tax - t.deposited_amount)} on {t.deduction_number}.",
                }
            )
        if t.section_rule.verification_status != "VERIFIED":
            exceptions.append(
                {
                    "deduction_number": t.deduction_number,
                    "exception_code": "UNVERIFIED_SECTION_RULE",
                    "detail": f"Section {t.section_code} v{t.section_rule.version} requires practitioner verification against official CBDT notification.",
                }
            )

    challans = (
        db.scalars(
            select(TdsChallan)
            .where(
                TdsChallan.company_id == company.id,
                TdsChallan.financial_year_id == fy.id,
                TdsChallan.quarter == quarter,
                TdsChallan.tax_type == tax_type,
            )
            .order_by(asc(TdsChallan.deposit_date))
        )
        .unique()
        .all()
    )
    challan_rows = [
        {
            "challan_number": c.challan_number,
            "bsr_code": c.bsr_code,
            "challan_serial_no": c.challan_serial_no,
            "deposit_date": c.deposit_date.isoformat(),
            "section_code": c.section_code,
            "tax_amount": str(c.tax_amount),
            "interest_amount": str(c.interest_amount),
            "late_fee_amount": str(c.late_fee_amount),
            "total_amount": str(c.total_amount),
            "status": c.status,
        }
        for c in challans
    ]

    # GL Liability Reconciliation across all non-reversed FY transactions of this tax_type vs Payable Ledger GL balance
    fy_all = list(
        db.scalars(
            select(TdsTransaction).where(
                TdsTransaction.company_id == company.id,
                TdsTransaction.financial_year_id == fy.id,
                TdsTransaction.tax_type == tax_type,
                TdsTransaction.status != "REVERSED",
            )
        ).all()
    )
    fy_pending = _q4(sum((t.total_tax - t.deposited_amount for t in fy_all), Decimal("0.0000")))

    liab_lids: set[uuid.UUID] = {t.liability_ledger_id for t in fy_all}
    default_lid = settings.default_tds_payable_ledger_id if tax_type == "TDS" else settings.default_tcs_payable_ledger_id
    if default_lid is not None:
        liab_lids.add(default_lid)

    gl_liab_bal = Decimal("0.0000")
    if liab_lids:
        for ob in db.scalars(
            select(LedgerOpeningBalance).where(
                LedgerOpeningBalance.financial_year_id == fy.id,
                LedgerOpeningBalance.ledger_id.in_(list(liab_lids)),
            )
        ).all():
            amt = _q4(Decimal(ob.amount))
            gl_liab_bal += amt if ob.direction == "CREDIT" else -amt
        row = db.execute(
            select(
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
            ).where(
                JournalEntry.company_id == company.id,
                JournalEntry.financial_year_id == fy.id,
                JournalEntry.ledger_id.in_(list(liab_lids)),
            )
        ).one()
        gl_liab_bal = _q4(gl_liab_bal + Decimal(str(row[0])) - Decimal(str(row[1])))

    diff = _q4(abs(fy_pending - gl_liab_bal))
    return TdsReturnSummaryResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        quarter=quarter,  # type: ignore[arg-type]
        form_type=form_type,  # type: ignore[arg-type]
        deductor_tan=settings.tan,
        deductor_pan=settings.pan,
        responsible_person_name=settings.responsible_person_name,
        total_gross_amount=str(tot_gross),
        total_tax_deducted=str(tot_ded),
        total_tax_deposited=str(tot_dep),
        pending_deposit_amount=str(_q4(tot_ded - tot_dep)),
        gl_liability_balance=str(gl_liab_bal),
        gl_reconciled=(diff == Decimal("0.0000")),
        gl_difference=str(diff),
        deductee_rows=deductee_rows,
        challan_rows=challan_rows,
        exceptions=exceptions,
        compliance_notice=TDS_COMPLIANCE_NOTICE,
    )
