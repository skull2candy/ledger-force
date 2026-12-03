"""FastAPI endpoints for Indian GST Masters, Tax Rules, Invoices, Returns, Reconciliation, and Gateways."""

import json
import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session, joinedload

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.modules.companies.service import get_authorized_company
from app.modules.gst.integrations import (
    UnconfiguredGatewayAdapter,
    build_einvoice_irn_payload,
    build_eway_bill_payload,
)
from app.modules.gst.models import (
    GstInvoice,
    GstInvoiceLine,
    GstParty,
    GstReconciliationRecord,
    GstTaxRule,
    HsnSacCode,
)
from app.modules.gst.schemas import (
    GstInvoiceCreateRequest,
    GstInvoiceLineResponse,
    GstInvoiceResponse,
    GstPartyCreateRequest,
    GstPartyResponse,
    Gstr1SummaryResponse,
    Gstr3bSummaryResponse,
    GstReconciliationRowResponse,
    GstReconciliationRunRequest,
    GstSettingsResponse,
    GstSettingsUpsertRequest,
    GstTaxRuleCreateRequest,
    GstTaxRuleResponse,
    HsnSacCreateRequest,
    HsnSacResponse,
)
from app.modules.gst.service import (
    _load_invoice,
    create_gst_invoice,
    create_gst_party,
    create_hsn_sac_code,
    create_tax_rule,
    get_gstr1_summary,
    get_gstr3b_summary,
    get_or_init_gst_settings,
    post_gst_invoice,
    run_gst_reconciliation,
    upsert_gst_settings,
)

router = APIRouter(tags=["gst-taxation"])


def _serialize_invoice(inv: GstInvoice) -> GstInvoiceResponse:
    return GstInvoiceResponse(
        id=inv.id,
        company_id=inv.company_id,
        financial_year_id=inv.financial_year_id,
        branch_id=inv.branch_id,
        document_type=inv.document_type,  # type: ignore[arg-type]
        document_number=inv.document_number,
        status=inv.status,
        document_date=inv.document_date,
        due_date=inv.due_date,
        party_id=inv.party_id,
        party_name=inv.party.legal_name,
        party_gstin=inv.party.gstin,
        party_registration_type=inv.party.registration_type,  # type: ignore[arg-type]
        original_invoice_id=inv.original_invoice_id,
        supplier_invoice_number=inv.supplier_invoice_number,
        supplier_invoice_date=inv.supplier_invoice_date,
        place_of_supply_state_code=inv.place_of_supply_state_code,
        company_state_code=inv.company_state_code,
        supply_scope=inv.supply_scope,  # type: ignore[arg-type]
        pricing_mode=inv.pricing_mode,  # type: ignore[arg-type]
        is_reverse_charge=inv.is_reverse_charge,
        itc_eligibility=inv.itc_eligibility,  # type: ignore[arg-type]
        currency_code=inv.currency_code,
        exchange_rate=str(inv.exchange_rate),
        gross_amount=str(inv.gross_amount),
        discount_total=str(inv.discount_total),
        taxable_value=str(inv.taxable_value),
        cgst_total=str(inv.cgst_total),
        sgst_total=str(inv.sgst_total),
        igst_total=str(inv.igst_total),
        cess_total=str(inv.cess_total),
        round_off_amount=str(inv.round_off_amount),
        grand_total=str(inv.grand_total),
        voucher_id=inv.voucher_id,
        e_invoice_status=inv.e_invoice_status,
        irn=inv.irn,
        eway_bill_status=inv.eway_bill_status,
        eway_bill_number=inv.eway_bill_number,
        notes=inv.notes,
        lines=[
            GstInvoiceLineResponse(
                id=l.id,
                line_number=l.line_number,
                hsn_sac_id=l.hsn_sac_id,
                hsn_sac_code=l.hsn_sac_code,
                supply_type=l.supply_type,  # type: ignore[arg-type]
                description=l.description,
                account_ledger_id=l.account_ledger_id,
                account_ledger_code=l.account_ledger.code,
                account_ledger_name=l.account_ledger.name,
                quantity=str(l.quantity),
                uqc=l.uqc,
                unit_price=str(l.unit_price),
                discount_percent=str(l.discount_percent),
                discount_amount=str(l.discount_amount),
                tax_rule_id=l.tax_rule_id,
                taxability=l.taxability,
                cgst_rate=str(l.cgst_rate),
                sgst_rate=str(l.sgst_rate),
                igst_rate=str(l.igst_rate),
                cess_rate=str(l.cess_rate),
                taxable_value=str(l.taxable_value),
                cgst_amount=str(l.cgst_amount),
                sgst_amount=str(l.sgst_amount),
                igst_amount=str(l.igst_amount),
                cess_amount=str(l.cess_amount),
                line_total=str(l.line_total),
                stock_item_id=l.stock_item_id,
                godown_id=l.godown_id,
                batch_id=l.batch_id,
                txn_unit_id=l.txn_unit_id,
                serial_numbers=(json.loads(l.serial_numbers_json) if l.serial_numbers_json else []),
            )
            for l in inv.lines
        ],
        created_at=inv.created_at,
    )


@router.get("/companies/{company_id}/gst/settings", response_model=GstSettingsResponse)
def get_gst_settings_endpoint(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> GstSettingsResponse:
    """Get company GST registration, tax ledger mappings, and verification status."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    s = get_or_init_gst_settings(db, organization_id=ctx.organization.id, company=company)
    return GstSettingsResponse(
        id=s.id,
        company_id=s.company_id,
        gstin=s.gstin,
        state_code=s.state_code,
        registration_type=s.registration_type,  # type: ignore[arg-type]
        output_cgst_ledger_id=s.output_cgst_ledger_id,
        output_sgst_ledger_id=s.output_sgst_ledger_id,
        output_igst_ledger_id=s.output_igst_ledger_id,
        output_cess_ledger_id=s.output_cess_ledger_id,
        input_cgst_ledger_id=s.input_cgst_ledger_id,
        input_sgst_ledger_id=s.input_sgst_ledger_id,
        input_igst_ledger_id=s.input_igst_ledger_id,
        input_cess_ledger_id=s.input_cess_ledger_id,
        rcm_cgst_payable_ledger_id=s.rcm_cgst_payable_ledger_id,
        rcm_sgst_payable_ledger_id=s.rcm_sgst_payable_ledger_id,
        rcm_igst_payable_ledger_id=s.rcm_igst_payable_ledger_id,
        rcm_cess_payable_ledger_id=s.rcm_cess_payable_ledger_id,
        round_off_ledger_id=s.round_off_ledger_id,
        e_invoice_threshold_note=s.e_invoice_threshold_note,
        eway_bill_threshold_note=s.eway_bill_threshold_note,
        rule_verification_status=s.rule_verification_status,
        verified_by_note=s.verified_by_note,
    )


@router.put("/companies/{company_id}/gst/settings", response_model=GstSettingsResponse)
def upsert_gst_settings_endpoint(
    company_id: uuid.UUID,
    payload: GstSettingsUpsertRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("tax:configure")),
    db: Session = Depends(get_db),
) -> GstSettingsResponse:
    """Update company GST settings and tax ledger mappings."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    s = upsert_gst_settings(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return GstSettingsResponse(
        id=s.id,
        company_id=s.company_id,
        gstin=s.gstin,
        state_code=s.state_code,
        registration_type=s.registration_type,  # type: ignore[arg-type]
        output_cgst_ledger_id=s.output_cgst_ledger_id,
        output_sgst_ledger_id=s.output_sgst_ledger_id,
        output_igst_ledger_id=s.output_igst_ledger_id,
        output_cess_ledger_id=s.output_cess_ledger_id,
        input_cgst_ledger_id=s.input_cgst_ledger_id,
        input_sgst_ledger_id=s.input_sgst_ledger_id,
        input_igst_ledger_id=s.input_igst_ledger_id,
        input_cess_ledger_id=s.input_cess_ledger_id,
        rcm_cgst_payable_ledger_id=s.rcm_cgst_payable_ledger_id,
        rcm_sgst_payable_ledger_id=s.rcm_sgst_payable_ledger_id,
        rcm_igst_payable_ledger_id=s.rcm_igst_payable_ledger_id,
        rcm_cess_payable_ledger_id=s.rcm_cess_payable_ledger_id,
        round_off_ledger_id=s.round_off_ledger_id,
        e_invoice_threshold_note=s.e_invoice_threshold_note,
        eway_bill_threshold_note=s.eway_bill_threshold_note,
        rule_verification_status=s.rule_verification_status,
        verified_by_note=s.verified_by_note,
    )


@router.get("/companies/{company_id}/gst/parties", response_model=list[GstPartyResponse])
def list_gst_parties_endpoint(
    company_id: uuid.UUID,
    party_type: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> list[GstPartyResponse]:
    """List Customer & Supplier GST masters."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    stmt = (
        select(GstParty)
        .options(joinedload(GstParty.ledger))
        .where(GstParty.organization_id == ctx.organization.id, GstParty.company_id == company.id)
    )
    if party_type:
        stmt = stmt.where(GstParty.party_type.in_((party_type.upper(), "BOTH")))
    rows = list(db.scalars(stmt.order_by(asc(GstParty.code))).all())
    return [
        GstPartyResponse(
            id=p.id,
            company_id=p.company_id,
            ledger_id=p.ledger_id,
            ledger_code=p.ledger.code,
            ledger_name=p.ledger.name,
            party_type=p.party_type,  # type: ignore[arg-type]
            code=p.code,
            legal_name=p.legal_name,
            trade_name=p.trade_name,
            registration_type=p.registration_type,  # type: ignore[arg-type]
            gstin=p.gstin,
            pan=p.pan,
            state_code=p.state_code,
            billing_address=p.billing_address,
            shipping_address=p.shipping_address,
            email=p.email,
            phone=p.phone,
            credit_days=p.credit_days,
            is_active=p.is_active,
        )
        for p in rows
    ]


@router.post("/companies/{company_id}/gst/parties", response_model=GstPartyResponse, status_code=status.HTTP_201_CREATED)
def create_gst_party_endpoint(
    company_id: uuid.UUID,
    payload: GstPartyCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> GstPartyResponse:
    """Create a Customer or Supplier GST master."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    p = create_gst_party(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    p = db.scalar(select(GstParty).options(joinedload(GstParty.ledger)).where(GstParty.id == p.id))  # type: ignore[assignment]
    return GstPartyResponse(
        id=p.id,
        company_id=p.company_id,
        ledger_id=p.ledger_id,
        ledger_code=p.ledger.code,
        ledger_name=p.ledger.name,
        party_type=p.party_type,  # type: ignore[arg-type]
        code=p.code,
        legal_name=p.legal_name,
        trade_name=p.trade_name,
        registration_type=p.registration_type,  # type: ignore[arg-type]
        gstin=p.gstin,
        pan=p.pan,
        state_code=p.state_code,
        billing_address=p.billing_address,
        shipping_address=p.shipping_address,
        email=p.email,
        phone=p.phone,
        credit_days=p.credit_days,
        is_active=p.is_active,
    )


@router.get("/companies/{company_id}/gst/hsn-sac", response_model=list[HsnSacResponse])
def list_hsn_sac_endpoint(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> list[HsnSacResponse]:
    """List HSN/SAC classification codes."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = list(
        db.scalars(
            select(HsnSacCode)
            .where(HsnSacCode.organization_id == ctx.organization.id, HsnSacCode.company_id == company.id)
            .order_by(asc(HsnSacCode.code))
        ).all()
    )
    return [
        HsnSacResponse(
            id=r.id,
            company_id=r.company_id,
            code=r.code,
            supply_type=r.supply_type,  # type: ignore[arg-type]
            description=r.description,
            uqc=r.uqc,
            is_active=r.is_active,
        )
        for r in rows
    ]


@router.post("/companies/{company_id}/gst/hsn-sac", response_model=HsnSacResponse, status_code=status.HTTP_201_CREATED)
def create_hsn_sac_endpoint(
    company_id: uuid.UUID,
    payload: HsnSacCreateRequest,
    ctx: TenantContext = Depends(require_permission("tax:configure")),
    db: Session = Depends(get_db),
) -> HsnSacResponse:
    """Create an HSN or SAC classification code."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    r = create_hsn_sac_code(db, ctx=ctx, company=company, payload=payload)
    return HsnSacResponse(
        id=r.id,
        company_id=r.company_id,
        code=r.code,
        supply_type=r.supply_type,  # type: ignore[arg-type]
        description=r.description,
        uqc=r.uqc,
        is_active=r.is_active,
    )


@router.get("/companies/{company_id}/gst/tax-rules", response_model=list[GstTaxRuleResponse])
def list_tax_rules_endpoint(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> list[GstTaxRuleResponse]:
    """List versioned, effective-dated GST tax rules."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = list(
        db.scalars(
            select(GstTaxRule)
            .options(joinedload(GstTaxRule.hsn_sac))
            .where(GstTaxRule.organization_id == ctx.organization.id, GstTaxRule.company_id == company.id)
            .order_by(asc(GstTaxRule.rule_code), desc(GstTaxRule.version))
        ).all()
    )
    return [
        GstTaxRuleResponse(
            id=r.id,
            company_id=r.company_id,
            rule_code=r.rule_code,
            version=r.version,
            hsn_sac_id=r.hsn_sac_id,
            hsn_sac_code=r.hsn_sac.code if r.hsn_sac else None,
            supply_type=r.supply_type,
            taxability=r.taxability,
            cgst_rate=str(r.cgst_rate),
            sgst_rate=str(r.sgst_rate),
            igst_rate=str(r.igst_rate),
            cess_rate=str(r.cess_rate),
            is_reverse_charge_default=r.is_reverse_charge_default,
            itc_eligible_default=r.itc_eligible_default,
            effective_from=r.effective_from,
            effective_to=r.effective_to,
            notification_reference=r.notification_reference,
            verification_status=r.verification_status,
            is_active=r.is_active,
        )
        for r in rows
    ]


@router.post("/companies/{company_id}/gst/tax-rules", response_model=GstTaxRuleResponse, status_code=status.HTTP_201_CREATED)
def create_tax_rule_endpoint(
    company_id: uuid.UUID,
    payload: GstTaxRuleCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("tax:configure")),
    db: Session = Depends(get_db),
) -> GstTaxRuleResponse:
    """Create a versioned, effective-dated GST tax rule."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    r = create_tax_rule(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    r = db.scalar(select(GstTaxRule).options(joinedload(GstTaxRule.hsn_sac)).where(GstTaxRule.id == r.id))  # type: ignore[assignment]
    return GstTaxRuleResponse(
        id=r.id,
        company_id=r.company_id,
        rule_code=r.rule_code,
        version=r.version,
        hsn_sac_id=r.hsn_sac_id,
        hsn_sac_code=r.hsn_sac.code if r.hsn_sac else None,
        supply_type=r.supply_type,
        taxability=r.taxability,
        cgst_rate=str(r.cgst_rate),
        sgst_rate=str(r.sgst_rate),
        igst_rate=str(r.igst_rate),
        cess_rate=str(r.cess_rate),
        is_reverse_charge_default=r.is_reverse_charge_default,
        itc_eligible_default=r.itc_eligible_default,
        effective_from=r.effective_from,
        effective_to=r.effective_to,
        notification_reference=r.notification_reference,
        verification_status=r.verification_status,
        is_active=r.is_active,
    )


@router.get("/companies/{company_id}/gst/invoices", response_model=list[GstInvoiceResponse])
def list_gst_invoices_endpoint(
    company_id: uuid.UUID,
    document_type: str | None = Query(default=None),
    doc_status: str | None = Query(default=None, alias="status"),
    ctx: TenantContext = Depends(require_permission("voucher:read")),
    db: Session = Depends(get_db),
) -> list[GstInvoiceResponse]:
    """List Sales Invoices, Purchase Bills, Credit Notes, and Debit Notes."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    stmt = (
        select(GstInvoice)
        .options(
            joinedload(GstInvoice.party),
            joinedload(GstInvoice.lines).joinedload(GstInvoiceLine.account_ledger),
        )
        .where(GstInvoice.organization_id == ctx.organization.id, GstInvoice.company_id == company.id)
    )
    if document_type:
        stmt = stmt.where(GstInvoice.document_type == document_type.upper())
    if doc_status:
        stmt = stmt.where(GstInvoice.status == doc_status.upper())
    rows = list(db.scalars(stmt.order_by(desc(GstInvoice.document_date), desc(GstInvoice.created_at))).unique().all())
    return [_serialize_invoice(r) for r in rows]


@router.post("/companies/{company_id}/gst/invoices", response_model=GstInvoiceResponse, status_code=status.HTTP_201_CREATED)
def create_gst_invoice_endpoint(
    company_id: uuid.UUID,
    payload: GstInvoiceCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("voucher:post")),
    db: Session = Depends(get_db),
) -> GstInvoiceResponse:
    """Create a DRAFT GST document with computed exclusive/inclusive taxes."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    inv = create_gst_invoice(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_invoice(inv)


@router.get("/companies/{company_id}/gst/invoices/{invoice_id}", response_model=GstInvoiceResponse)
def get_gst_invoice_endpoint(
    company_id: uuid.UUID,
    invoice_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("voucher:read")),
    db: Session = Depends(get_db),
) -> GstInvoiceResponse:
    """Fetch a single GST document."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    inv = _load_invoice(db, organization_id=ctx.organization.id, company_id=company.id, invoice_id=invoice_id)
    return _serialize_invoice(inv)


@router.post("/companies/{company_id}/gst/invoices/{invoice_id}/post", response_model=GstInvoiceResponse)
def post_gst_invoice_endpoint(
    company_id: uuid.UUID,
    invoice_id: uuid.UUID,
    request: Request,
    ctx: TenantContext = Depends(require_permission("voucher:post")),
    db: Session = Depends(get_db),
) -> GstInvoiceResponse:
    """Atomically finalize GST document numbering and post its General Ledger voucher."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    inv = post_gst_invoice(
        db,
        ctx=ctx,
        company=company,
        invoice_id=invoice_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_invoice(inv)


@router.post("/companies/{company_id}/gst/invoices/{invoice_id}/e-invoice/preview")
def preview_einvoice_irn_endpoint(
    company_id: uuid.UUID,
    invoice_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("voucher:read")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Build NIC E-Invoice v1.1 payload and return gateway readiness status (requires IRP credentials)."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    inv = _load_invoice(db, organization_id=ctx.organization.id, company_id=company.id, invoice_id=invoice_id)
    settings = get_or_init_gst_settings(db, organization_id=ctx.organization.id, company=company)
    payload = build_einvoice_irn_payload(company=company, settings=settings, invoice=inv, party=inv.party)
    dispatch = UnconfiguredGatewayAdapter().generate_irn(payload=payload)
    return {"status": dispatch.status, "message": dispatch.message, "payload": dispatch.payload}


@router.post("/companies/{company_id}/gst/invoices/{invoice_id}/eway-bill/preview")
def preview_eway_bill_endpoint(
    company_id: uuid.UUID,
    invoice_id: uuid.UUID,
    transporter_id: str | None = Query(default=None),
    vehicle_number: str | None = Query(default=None),
    distance_km: int | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("voucher:read")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Build NIC E-Way Bill payload and return gateway readiness status (requires EWB credentials)."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    inv = _load_invoice(db, organization_id=ctx.organization.id, company_id=company.id, invoice_id=invoice_id)
    settings = get_or_init_gst_settings(db, organization_id=ctx.organization.id, company=company)
    payload = build_eway_bill_payload(
        company=company,
        settings=settings,
        invoice=inv,
        party=inv.party,
        transporter_id=transporter_id,
        vehicle_number=vehicle_number,
        distance_km=distance_km,
    )
    dispatch = UnconfiguredGatewayAdapter().generate_eway_bill(payload=payload)
    return {"status": dispatch.status, "message": dispatch.message, "payload": dispatch.payload}


@router.get("/companies/{company_id}/gst/returns/gstr1", response_model=Gstr1SummaryResponse)
def gstr1_endpoint(
    company_id: uuid.UUID,
    from_date: date = Query(...),
    to_date: date = Query(...),
    b2cl_threshold: Decimal = Query(default=Decimal("250000"), ge=0),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> Gstr1SummaryResponse:
    """Prepare GSTR-1 return tables and reconcile against General Ledger output tax."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_gstr1_summary(
        db,
        ctx=ctx,
        company=company,
        from_date=from_date,
        to_date=to_date,
        b2cl_threshold=b2cl_threshold,
    )


@router.get("/companies/{company_id}/gst/returns/gstr3b", response_model=Gstr3bSummaryResponse)
def gstr3b_endpoint(
    company_id: uuid.UUID,
    from_date: date = Query(...),
    to_date: date = Query(...),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> Gstr3bSummaryResponse:
    """Compute GSTR-3B working summary for outward tax, RCM, and ITC."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_gstr3b_summary(db, ctx=ctx, company=company, from_date=from_date, to_date=to_date)


@router.post("/companies/{company_id}/gst/reconciliation/run", response_model=list[GstReconciliationRowResponse])
def run_gst_reconciliation_endpoint(
    company_id: uuid.UUID,
    payload: GstReconciliationRunRequest,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> list[GstReconciliationRowResponse]:
    """Reconcile portal GSTR-2B/2A entries against posted purchase books."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = run_gst_reconciliation(
        db,
        ctx=ctx,
        company=company,
        from_date=payload.from_date,
        to_date=payload.to_date,
        portal_rows=payload.portal_rows,
    )
    return [
        GstReconciliationRowResponse(
            id=r.id,
            counterparty_gstin=r.counterparty_gstin,
            document_number=r.document_number,
            document_date=r.document_date,
            portal_taxable_value=str(r.portal_taxable_value),
            portal_tax_total=str(r.portal_tax_total),
            books_taxable_value=str(r.books_taxable_value),
            books_tax_total=str(r.books_tax_total),
            variance_amount=str(r.variance_amount),
            match_status=r.match_status,
            matched_invoice_id=r.matched_invoice_id,
        )
        for r in rows
    ]


@router.get("/companies/{company_id}/gst/reconciliation", response_model=list[GstReconciliationRowResponse])
def list_gst_reconciliation_endpoint(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> list[GstReconciliationRowResponse]:
    """List saved GST 2B/2A reconciliation records."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = list(
        db.scalars(
            select(GstReconciliationRecord)
            .where(
                GstReconciliationRecord.organization_id == ctx.organization.id,
                GstReconciliationRecord.company_id == company.id,
            )
            .order_by(desc(GstReconciliationRecord.reconciled_at))
            .limit(200)
        ).all()
    )
    return [
        GstReconciliationRowResponse(
            id=r.id,
            counterparty_gstin=r.counterparty_gstin,
            document_number=r.document_number,
            document_date=r.document_date,
            portal_taxable_value=str(r.portal_taxable_value),
            portal_tax_total=str(r.portal_tax_total),
            books_taxable_value=str(r.books_taxable_value),
            books_tax_total=str(r.books_tax_total),
            variance_amount=str(r.variance_amount),
            match_status=r.match_status,
            matched_invoice_id=r.matched_invoice_id,
        )
        for r in rows
    ]
