"""FastAPI endpoints for configurable Indian TDS/TCS settings, parties, rules, deductions, challans & returns."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session, joinedload

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.modules.companies.service import get_authorized_company
from app.modules.tds.models import (
    TdsChallan,
    TdsChallanAllocation,
    TdsParty,
    TdsSectionRule,
    TdsTransaction,
)
from app.modules.tds.schemas import (
    TdsCalculatePreviewRequest,
    TdsCalculationPreviewResponse,
    TdsChallanAllocationResponse,
    TdsChallanCreateRequest,
    TdsChallanResponse,
    TdsPartyCreateRequest,
    TdsPartyResponse,
    TdsQuarter,
    TdsReturnForm,
    TdsReturnSummaryResponse,
    TdsSectionRuleCreateRequest,
    TdsSectionRuleResponse,
    TdsSettingsResponse,
    TdsSettingsUpsertRequest,
    TdsTaxType,
    TdsTransactionCreateRequest,
    TdsTransactionResponse,
)
from app.modules.tds.service import (
    calculate_withholding_preview,
    create_and_pay_challan,
    create_tds_party,
    create_tds_section_rule,
    create_tds_transaction,
    get_or_init_tds_settings,
    get_tds_return_summary,
    reverse_tds_transaction,
    upsert_tds_settings,
)

router = APIRouter(tags=["tds-tcs"])


class ReverseTdsRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


def _serialize_party(p: TdsParty) -> TdsPartyResponse:
    return TdsPartyResponse(
        id=p.id,
        company_id=p.company_id,
        ledger_id=p.ledger_id,
        ledger_code=p.ledger.code,
        ledger_name=p.ledger.name,
        party_role=p.party_role,  # type: ignore[arg-type]
        code=p.code,
        legal_name=p.legal_name,
        deductee_type=p.deductee_type,  # type: ignore[arg-type]
        residential_status=p.residential_status,
        pan=p.pan,
        pan_status=p.pan_status,  # type: ignore[arg-type]
        pan_aadhaar_linked=p.pan_aadhaar_linked,
        lower_deduction_cert_no=p.lower_deduction_cert_no,
        lower_deduction_rate=str(p.lower_deduction_rate) if p.lower_deduction_rate is not None else None,
        lower_cert_valid_from=p.lower_cert_valid_from,
        lower_cert_valid_to=p.lower_cert_valid_to,
        lower_cert_limit=str(p.lower_cert_limit) if p.lower_cert_limit is not None else None,
        is_active=p.is_active,
    )


def _serialize_rule(r: TdsSectionRule) -> TdsSectionRuleResponse:
    return TdsSectionRuleResponse(
        id=r.id,
        company_id=r.company_id,
        tax_type=r.tax_type,  # type: ignore[arg-type]
        section_code=r.section_code,
        version=r.version,
        return_form_type=r.return_form_type,  # type: ignore[arg-type]
        deductee_type=r.deductee_type,  # type: ignore[arg-type]
        nature_of_payment=r.nature_of_payment,
        base_rate_percent=str(r.base_rate_percent),
        surcharge_percent=str(r.surcharge_percent),
        health_education_cess_percent=str(r.health_education_cess_percent),
        higher_rate_no_pan_percent=str(r.higher_rate_no_pan_percent) if r.higher_rate_no_pan_percent is not None else None,
        single_txn_threshold=str(r.single_txn_threshold),
        cumulative_fy_threshold=str(r.cumulative_fy_threshold),
        threshold_mode=r.threshold_mode,  # type: ignore[arg-type]
        effective_from=r.effective_from,
        effective_to=r.effective_to,
        liability_ledger_id=r.liability_ledger_id,
        official_reference=r.official_reference,
        verification_status=r.verification_status,
        is_active=r.is_active,
    )


def _serialize_txn(t: TdsTransaction) -> TdsTransactionResponse:
    return TdsTransactionResponse(
        id=t.id,
        company_id=t.company_id,
        financial_year_id=t.financial_year_id,
        deduction_number=t.deduction_number,
        tax_type=t.tax_type,  # type: ignore[arg-type]
        section_rule_id=t.section_rule_id,
        section_code=t.section_code,
        return_form_type=t.return_form_type,  # type: ignore[arg-type]
        party_id=t.party_id,
        party_code=t.party.code,
        party_name=t.party.legal_name,
        party_pan=t.party.pan,
        txn_date=t.txn_date,
        quarter=t.quarter,  # type: ignore[arg-type]
        gross_amount=str(t.gross_amount),
        ytd_prior_gross=str(t.ytd_prior_gross),
        taxable_base_amount=str(t.taxable_base_amount),
        applied_rate_percent=str(t.applied_rate_percent),
        base_tax_amount=str(t.base_tax_amount),
        surcharge_amount=str(t.surcharge_amount),
        cess_amount=str(t.cess_amount),
        total_tax=str(t.total_tax),
        net_party_amount=str(t.net_party_amount),
        deposited_amount=str(t.deposited_amount),
        posting_mode=t.posting_mode,  # type: ignore[arg-type]
        voucher_id=t.voucher_id,
        source_gst_invoice_id=t.source_gst_invoice_id,
        applied_exception_type=t.applied_exception_type,
        exception_notes=t.exception_notes,
        status=t.status,
        reference_number=t.reference_number,
        created_at=t.created_at,
    )


def _serialize_challan(c: TdsChallan) -> TdsChallanResponse:
    return TdsChallanResponse(
        id=c.id,
        company_id=c.company_id,
        financial_year_id=c.financial_year_id,
        challan_number=c.challan_number,
        tax_type=c.tax_type,  # type: ignore[arg-type]
        section_code=c.section_code,
        quarter=c.quarter,  # type: ignore[arg-type]
        bsr_code=c.bsr_code,
        challan_serial_no=c.challan_serial_no,
        deposit_date=c.deposit_date,
        minor_head_code=c.minor_head_code,
        tax_amount=str(c.tax_amount),
        interest_amount=str(c.interest_amount),
        late_fee_amount=str(c.late_fee_amount),
        penalty_amount=str(c.penalty_amount),
        total_amount=str(c.total_amount),
        status=c.status,
        voucher_id=c.voucher_id,
        allocations=[
            TdsChallanAllocationResponse(
                tds_transaction_id=a.tds_transaction_id,
                deduction_number=a.tds_transaction.deduction_number,
                party_name=a.tds_transaction.party.legal_name,
                allocated_amount=str(a.allocated_amount),
            )
            for a in c.allocations
        ],
    )


@router.get("/companies/{company_id}/tds/settings", response_model=TdsSettingsResponse)
def get_settings(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:read")),
) -> TdsSettingsResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    s = get_or_init_tds_settings(db, organization_id=ctx.organization.id, company=company)
    return TdsSettingsResponse(
        id=s.id,
        company_id=s.company_id,
        tan=s.tan,
        pan=s.pan,
        deductor_category=s.deductor_category,  # type: ignore[arg-type]
        responsible_person_name=s.responsible_person_name,
        responsible_person_designation=s.responsible_person_designation,
        responsible_person_pan=s.responsible_person_pan,
        responsible_person_email=s.responsible_person_email,
        responsible_person_phone=s.responsible_person_phone,
        state_code=s.state_code,
        default_tds_payable_ledger_id=s.default_tds_payable_ledger_id,
        default_tcs_payable_ledger_id=s.default_tcs_payable_ledger_id,
        default_interest_late_fee_ledger_id=s.default_interest_late_fee_ledger_id,
        verification_status=s.verification_status,
        verified_by_note=s.verified_by_note,
    )


@router.put("/companies/{company_id}/tds/settings", response_model=TdsSettingsResponse)
def update_settings(
    company_id: uuid.UUID,
    payload: TdsSettingsUpsertRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tax:configure")),
) -> TdsSettingsResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    s = upsert_tds_settings(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return TdsSettingsResponse(
        id=s.id,
        company_id=s.company_id,
        tan=s.tan,
        pan=s.pan,
        deductor_category=s.deductor_category,  # type: ignore[arg-type]
        responsible_person_name=s.responsible_person_name,
        responsible_person_designation=s.responsible_person_designation,
        responsible_person_pan=s.responsible_person_pan,
        responsible_person_email=s.responsible_person_email,
        responsible_person_phone=s.responsible_person_phone,
        state_code=s.state_code,
        default_tds_payable_ledger_id=s.default_tds_payable_ledger_id,
        default_tcs_payable_ledger_id=s.default_tcs_payable_ledger_id,
        default_interest_late_fee_ledger_id=s.default_interest_late_fee_ledger_id,
        verification_status=s.verification_status,
        verified_by_note=s.verified_by_note,
    )


@router.get("/companies/{company_id}/tds/parties", response_model=list[TdsPartyResponse])
def list_parties(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:read")),
) -> list[TdsPartyResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = db.scalars(
        select(TdsParty).options(joinedload(TdsParty.ledger)).where(TdsParty.company_id == company.id).order_by(asc(TdsParty.code))
    ).all()
    return [_serialize_party(p) for p in rows]


@router.post("/companies/{company_id}/tds/parties", response_model=TdsPartyResponse, status_code=status.HTTP_201_CREATED)
def add_party(
    company_id: uuid.UUID,
    payload: TdsPartyCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:write")),
) -> TdsPartyResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    p = create_tds_party(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_party(p)


@router.get("/companies/{company_id}/tds/section-rules", response_model=list[TdsSectionRuleResponse])
def list_section_rules(
    company_id: uuid.UUID,
    tax_type: TdsTaxType | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:read")),
) -> list[TdsSectionRuleResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    stmt = select(TdsSectionRule).where(TdsSectionRule.company_id == company.id).order_by(
        asc(TdsSectionRule.section_code), desc(TdsSectionRule.version)
    )
    if tax_type is not None:
        stmt = stmt.where(TdsSectionRule.tax_type == tax_type)
    rows = db.scalars(stmt).all()
    return [_serialize_rule(r) for r in rows]


@router.post("/companies/{company_id}/tds/section-rules", response_model=TdsSectionRuleResponse, status_code=status.HTTP_201_CREATED)
def add_section_rule(
    company_id: uuid.UUID,
    payload: TdsSectionRuleCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tax:configure")),
) -> TdsSectionRuleResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    r = create_tds_section_rule(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_rule(r)


@router.post("/companies/{company_id}/tds/calculate-preview", response_model=TdsCalculationPreviewResponse)
def preview_calculation(
    company_id: uuid.UUID,
    payload: TdsCalculatePreviewRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:read")),
) -> TdsCalculationPreviewResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    preview, _, _, _ = calculate_withholding_preview(db, ctx=ctx, company=company, payload=payload)
    return preview


@router.get("/companies/{company_id}/tds/transactions", response_model=list[TdsTransactionResponse])
def list_transactions(
    company_id: uuid.UUID,
    tax_type: TdsTaxType | None = Query(default=None),
    quarter: TdsQuarter | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:read")),
) -> list[TdsTransactionResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    stmt = (
        select(TdsTransaction)
        .options(joinedload(TdsTransaction.party), joinedload(TdsTransaction.section_rule))
        .where(TdsTransaction.company_id == company.id)
        .order_by(desc(TdsTransaction.txn_date), desc(TdsTransaction.created_at))
    )
    if tax_type is not None:
        stmt = stmt.where(TdsTransaction.tax_type == tax_type)
    if quarter is not None:
        stmt = stmt.where(TdsTransaction.quarter == quarter)
    rows = db.scalars(stmt).all()
    return [_serialize_txn(t) for t in rows]


@router.post("/companies/{company_id}/tds/transactions", response_model=TdsTransactionResponse, status_code=status.HTTP_201_CREATED)
def record_transaction(
    company_id: uuid.UUID,
    payload: TdsTransactionCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:post")),
) -> TdsTransactionResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    txn = create_tds_transaction(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_txn(txn)


@router.post("/companies/{company_id}/tds/transactions/{transaction_id}/reverse", response_model=TdsTransactionResponse)
def reverse_transaction(
    company_id: uuid.UUID,
    transaction_id: uuid.UUID,
    payload: ReverseTdsRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:reconcile")),
) -> TdsTransactionResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    txn = reverse_tds_transaction(
        db,
        ctx=ctx,
        company=company,
        transaction_id=transaction_id,
        reason=payload.reason,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_txn(txn)


@router.get("/companies/{company_id}/tds/challans", response_model=list[TdsChallanResponse])
def list_challans(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:read")),
) -> list[TdsChallanResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = (
        db.scalars(
            select(TdsChallan)
            .options(joinedload(TdsChallan.allocations).joinedload(TdsChallanAllocation.tds_transaction).joinedload(TdsTransaction.party))
            .where(TdsChallan.company_id == company.id)
            .order_by(desc(TdsChallan.deposit_date), desc(TdsChallan.created_at))
        )
        .unique()
        .all()
    )
    return [_serialize_challan(c) for c in rows]


@router.post("/companies/{company_id}/tds/challans", response_model=TdsChallanResponse, status_code=status.HTTP_201_CREATED)
def record_challan(
    company_id: uuid.UUID,
    payload: TdsChallanCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:post")),
) -> TdsChallanResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    ch = create_and_pay_challan(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_challan(ch)


@router.get("/companies/{company_id}/tds/returns", response_model=TdsReturnSummaryResponse)
def get_returns(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID = Query(...),
    quarter: TdsQuarter = Query(...),
    form_type: TdsReturnForm = Query(default="26Q"),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("tds:read")),
) -> TdsReturnSummaryResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_tds_return_summary(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        quarter=quarter,
        form_type=form_type,
    )
