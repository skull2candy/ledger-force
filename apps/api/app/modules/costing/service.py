"""Business logic for Cost Accounting, Overhead Allocations, Departmental Budgets, Project Profitability & Variance."""

import uuid
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.modules.companies.models import Branch, Company, FinancialYear
from app.modules.costing.models import (
    CostAllocationBatch,
    CostAllocationLine,
    CostAllocationRule,
    CostAllocationTarget,
    CostBudget,
    CostBudgetLine,
    CostCentreProfile,
)
from app.modules.costing.schemas import (
    BudgetVarianceResponse,
    BudgetVarianceRow,
    CostAllocationBatchResponse,
    CostAllocationExecuteRequest,
    CostAllocationLineResponse,
    CostAllocationRuleCreateRequest,
    CostAllocationRuleResponse,
    CostAllocationTargetResponse,
    CostAnalysisCategoryRow,
    CostAnalysisResponse,
    CostBudgetCreateRequest,
    CostBudgetLineResponse,
    CostBudgetResponse,
    CostCentreProfileResponse,
    CostCentreProfileUpsertRequest,
    ProjectProfitabilityResponse,
    ProjectProfitabilityRow,
)
from app.modules.ledger.models import JournalEntry
from app.modules.ledger.schemas import VoucherCreateRequest, VoucherLineInput
from app.modules.ledger.service import create_draft_voucher, post_voucher, reverse_voucher
from app.modules.masters.models import AccountGroup, CostCategory, CostCentre, Ledger


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _resolve_fy(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company: Company,
    financial_year_id: uuid.UUID | None,
    session_fy_id: uuid.UUID | None,
    on_date: date | None = None,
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
        if fy is not None:
            return fy
    if on_date is not None:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.organization_id == organization_id,
                FinancialYear.company_id == company.id,
                FinancialYear.start_date <= on_date,
                FinancialYear.end_date >= on_date,
            )
        )
        if fy is not None:
            return fy
    fy = db.scalar(
        select(FinancialYear)
        .where(FinancialYear.organization_id == organization_id, FinancialYear.company_id == company.id)
        .order_by(FinancialYear.is_default.desc(), FinancialYear.start_date.desc())
    )
    if fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message="No financial year configured for this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return fy


def _require_cost_centre(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    cost_centre_id: uuid.UUID,
) -> CostCentre:
    cc = db.scalar(
        select(CostCentre)
        .options(joinedload(CostCentre.category))
        .where(
            CostCentre.id == cost_centre_id,
            CostCentre.organization_id == organization_id,
            CostCentre.company_id == company_id,
        )
    )
    if cc is None:
        raise AppError(
            code="COST_CENTRE_NOT_FOUND",
            message="Cost centre not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return cc


def _require_ledger(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    ledger_id: uuid.UUID,
) -> Ledger:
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
            message="Active ledger not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return led


def upsert_cost_centre_profile(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: CostCentreProfileUpsertRequest,
    request_id: str | None,
    ip_address: str | None,
) -> CostCentreProfileResponse:
    cc = _require_cost_centre(
        db, organization_id=ctx.organization.id, company_id=company.id, cost_centre_id=payload.cost_centre_id
    )
    if payload.branch_id is not None:
        br = db.scalar(
            select(Branch.id).where(Branch.id == payload.branch_id, Branch.company_id == company.id)
        )
        if br is None:
            raise AppError(code="BRANCH_NOT_FOUND", message="Branch not found.", status_code=404)

    prof = db.scalar(
        select(CostCentreProfile).where(
            CostCentreProfile.company_id == company.id,
            CostCentreProfile.cost_centre_id == cc.id,
        )
    )
    if prof is None:
        prof = CostCentreProfile(
            organization_id=ctx.organization.id,
            company_id=company.id,
            cost_centre_id=cc.id,
        )
        db.add(prof)
    prof.branch_id = payload.branch_id
    prof.centre_type = payload.centre_type
    prof.project_status = payload.project_status
    prof.start_date = payload.start_date
    prof.end_date = payload.end_date
    prof.estimated_revenue = _q4(payload.estimated_revenue)
    prof.estimated_cost = _q4(payload.estimated_cost)
    prof.manager_name = payload.manager_name
    prof.notes = payload.notes
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="costing.profile.upserted",
        entity_type="cost_centre_profile",
        entity_id=str(prof.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"cost_centre_code": cc.code, "centre_type": prof.centre_type},
    )
    db.commit()
    db.refresh(prof)
    return CostCentreProfileResponse(
        id=prof.id,
        company_id=company.id,
        cost_centre_id=cc.id,
        cost_centre_code=cc.code,
        cost_centre_name=cc.name,
        category_name=cc.category.name,
        branch_id=prof.branch_id,
        centre_type=prof.centre_type,  # type: ignore[arg-type]
        project_status=prof.project_status,  # type: ignore[arg-type]
        start_date=prof.start_date,
        end_date=prof.end_date,
        estimated_revenue=str(_q4(prof.estimated_revenue)),
        estimated_cost=str(_q4(prof.estimated_cost)),
        manager_name=prof.manager_name,
        notes=prof.notes,
    )


def list_cost_centre_profiles(
    db: Session, *, ctx: TenantContext, company: Company
) -> list[CostCentreProfileResponse]:
    centres = list(
        db.scalars(
            select(CostCentre)
            .options(joinedload(CostCentre.category))
            .where(CostCentre.organization_id == ctx.organization.id, CostCentre.company_id == company.id)
            .order_by(CostCentre.code.asc())
        ).all()
    )
    profs = {
        p.cost_centre_id: p
        for p in db.scalars(
            select(CostCentreProfile).where(CostCentreProfile.company_id == company.id)
        ).all()
    }
    rows: list[CostCentreProfileResponse] = []
    for cc in centres:
        p = profs.get(cc.id)
        rows.append(
            CostCentreProfileResponse(
                id=p.id if p else cc.id,
                company_id=company.id,
                cost_centre_id=cc.id,
                cost_centre_code=cc.code,
                cost_centre_name=cc.name,
                category_name=cc.category.name,
                branch_id=p.branch_id if p else None,
                centre_type=(p.centre_type if p else "DEPARTMENT"),  # type: ignore[arg-type]
                project_status=(p.project_status if p else "ACTIVE"),  # type: ignore[arg-type]
                start_date=p.start_date if p else None,
                end_date=p.end_date if p else None,
                estimated_revenue=str(_q4(p.estimated_revenue)) if p else "0.0000",
                estimated_cost=str(_q4(p.estimated_cost)) if p else "0.0000",
                manager_name=p.manager_name if p else None,
                notes=p.notes if p else None,
            )
        )
    return rows


def create_allocation_rule(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: CostAllocationRuleCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> CostAllocationRuleResponse:
    clean_code = payload.code.strip().upper()
    if (
        db.scalar(
            select(CostAllocationRule.id).where(
                CostAllocationRule.company_id == company.id, CostAllocationRule.code == clean_code
            )
        )
        is not None
    ):
        raise AppError(code="DUPLICATE_ALLOCATION_RULE", message=f"Rule '{clean_code}' already exists.", status_code=409)

    if payload.source_cost_centre_id is not None:
        _require_cost_centre(
            db, organization_id=ctx.organization.id, company_id=company.id, cost_centre_id=payload.source_cost_centre_id
        )
    if payload.source_ledger_id is not None:
        _require_ledger(db, organization_id=ctx.organization.id, company_id=company.id, ledger_id=payload.source_ledger_id)

    rule = CostAllocationRule(
        organization_id=ctx.organization.id,
        company_id=company.id,
        code=clean_code,
        name=payload.name.strip(),
        source_cost_centre_id=payload.source_cost_centre_id,
        source_ledger_id=payload.source_ledger_id,
        allocation_basis=payload.allocation_basis,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        description=payload.description,
    )
    db.add(rule)
    db.flush()

    for t in payload.targets:
        _require_cost_centre(
            db, organization_id=ctx.organization.id, company_id=company.id, cost_centre_id=t.target_cost_centre_id
        )
        if t.target_ledger_id is not None:
            _require_ledger(db, organization_id=ctx.organization.id, company_id=company.id, ledger_id=t.target_ledger_id)
        db.add(
            CostAllocationTarget(
                organization_id=ctx.organization.id,
                company_id=company.id,
                rule_id=rule.id,
                target_cost_centre_id=t.target_cost_centre_id,
                target_ledger_id=t.target_ledger_id,
                weight_or_percent=_q4(t.weight_or_percent),
            )
        )

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="costing.allocation_rule.created",
        entity_type="cost_allocation_rule",
        entity_id=str(rule.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": rule.code, "basis": rule.allocation_basis},
    )
    db.commit()
    return list_allocation_rules(db, ctx=ctx, company=company, rule_id=rule.id)[0]


def list_allocation_rules(
    db: Session, *, ctx: TenantContext, company: Company, rule_id: uuid.UUID | None = None
) -> list[CostAllocationRuleResponse]:
    stmt = (
        select(CostAllocationRule)
        .options(joinedload(CostAllocationRule.targets))
        .where(
            CostAllocationRule.organization_id == ctx.organization.id,
            CostAllocationRule.company_id == company.id,
        )
        .order_by(CostAllocationRule.code.asc())
    )
    if rule_id is not None:
        stmt = stmt.where(CostAllocationRule.id == rule_id)
    rules = list(db.scalars(stmt).unique().all())
    centres = {
        cc.id: cc
        for cc in db.scalars(select(CostCentre).where(CostCentre.company_id == company.id)).all()
    }
    return [
        CostAllocationRuleResponse(
            id=r.id,
            company_id=r.company_id,
            code=r.code,
            name=r.name,
            source_cost_centre_id=r.source_cost_centre_id,
            source_ledger_id=r.source_ledger_id,
            allocation_basis=r.allocation_basis,  # type: ignore[arg-type]
            effective_from=r.effective_from,
            effective_to=r.effective_to,
            description=r.description,
            is_active=r.is_active,
            targets=[
                CostAllocationTargetResponse(
                    id=t.id,
                    target_cost_centre_id=t.target_cost_centre_id,
                    target_cost_centre_code=centres[t.target_cost_centre_id].code,
                    target_cost_centre_name=centres[t.target_cost_centre_id].name,
                    target_ledger_id=t.target_ledger_id,
                    weight_or_percent=str(_q4(t.weight_or_percent)),
                )
                for t in r.targets
                if t.target_cost_centre_id in centres
            ],
        )
        for r in rules
    ]


def execute_cost_allocation(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: CostAllocationExecuteRequest,
    request_id: str | None,
    ip_address: str | None,
) -> CostAllocationBatchResponse:
    """Distribute cost pool across target Cost Centres & optionally post balanced GL Journal reclassification."""
    rule = db.scalar(
        select(CostAllocationRule)
        .options(joinedload(CostAllocationRule.targets))
        .where(
            CostAllocationRule.id == payload.rule_id,
            CostAllocationRule.organization_id == ctx.organization.id,
            CostAllocationRule.company_id == company.id,
            CostAllocationRule.is_active.is_(True),
        )
    )
    if rule is None:
        raise AppError(code="ALLOCATION_RULE_NOT_FOUND", message="Active cost allocation rule not found.", status_code=404)

    fy = _resolve_fy(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=payload.financial_year_id,
        session_fy_id=ctx.session.active_financial_year_id,
        on_date=payload.posting_date,
    )
    if fy.status != "OPEN":
        raise AppError(code="FINANCIAL_PERIOD_LOCKED", message=f"Financial year '{fy.label}' is {fy.status}.", status_code=409)

    src_ledger_id = payload.source_ledger_id or rule.source_ledger_id
    if src_ledger_id is None:
        raise AppError(
            code="SOURCE_LEDGER_REQUIRED",
            message="Specify source_ledger_id on rule or execution request.",
            status_code=422,
        )
    src_ledger = _require_ledger(db, organization_id=ctx.organization.id, company_id=company.id, ledger_id=src_ledger_id)

    if payload.explicit_pool_amount is not None:
        pool_amount = _q4(payload.explicit_pool_amount)
    else:
        stmt = select(
            func.coalesce(func.sum(JournalEntry.base_debit_amount - JournalEntry.base_credit_amount), 0)
        ).where(
            JournalEntry.organization_id == ctx.organization.id,
            JournalEntry.company_id == company.id,
            JournalEntry.financial_year_id == fy.id,
            JournalEntry.ledger_id == src_ledger.id,
            JournalEntry.entry_date >= payload.period_from,
            JournalEntry.entry_date <= payload.period_to,
        )
        if rule.source_cost_centre_id is not None:
            stmt = stmt.where(JournalEntry.cost_centre_id == rule.source_cost_centre_id)
        else:
            stmt = stmt.where(JournalEntry.cost_centre_id.is_(None))
        raw_pool = Decimal(str(db.scalar(stmt) or 0))
        pool_amount = _q4(raw_pool)

    if pool_amount <= Decimal("0"):
        raise AppError(
            code="EMPTY_COST_POOL",
            message="No positive cost pool found for the selected ledger/cost centre and period.",
            status_code=422,
        )

    total_weight = sum((t.weight_or_percent for t in rule.targets), Decimal("0"))
    if total_weight <= 0:
        raise AppError(code="INVALID_ALLOCATION_WEIGHTS", message="Allocation weights sum to zero.", status_code=422)

    try:
        seq_count = db.scalar(
            select(func.count(CostAllocationBatch.id)).where(
                CostAllocationBatch.company_id == company.id,
                CostAllocationBatch.financial_year_id == fy.id,
            )
        )
        batch_number = f"ALLOC-{fy.start_date.strftime('%y')}-{fy.end_date.strftime('%y')}-{int(seq_count or 0) + 1:05d}"

        batch = CostAllocationBatch(
            organization_id=ctx.organization.id,
            company_id=company.id,
            financial_year_id=fy.id,
            rule_id=rule.id,
            batch_number=batch_number,
            period_from=payload.period_from,
            period_to=payload.period_to,
            posting_date=payload.posting_date,
            source_ledger_id=src_ledger.id,
            source_cost_centre_id=rule.source_cost_centre_id,
            total_pool_amount=pool_amount,
            status="POSTED",
            notes=payload.notes,
            posted_by_user_id=ctx.user.id,
            posted_at=utcnow(),
        )
        db.add(batch)
        db.flush()

        running_alloc = Decimal("0.0000")
        voucher_lines: list[VoucherLineInput] = []
        created_lines: list[CostAllocationLine] = []

        for idx, t in enumerate(rule.targets):
            share_pct = _q4((t.weight_or_percent / total_weight) * Decimal("100"))
            if idx == len(rule.targets) - 1:
                amt = _q4(pool_amount - running_alloc)
            else:
                amt = _q2(pool_amount * t.weight_or_percent / total_weight).quantize(Decimal("0.0001"))
                running_alloc = _q4(running_alloc + amt)

            target_lid = t.target_ledger_id or src_ledger.id
            line = CostAllocationLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                batch_id=batch.id,
                target_cost_centre_id=t.target_cost_centre_id,
                target_ledger_id=target_lid,
                share_percent=share_pct,
                allocated_amount=amt,
            )
            db.add(line)
            created_lines.append(line)
            voucher_lines.append(
                VoucherLineInput(
                    ledger_id=target_lid,
                    cost_centre_id=t.target_cost_centre_id,
                    debit_amount=amt,
                    credit_amount=Decimal("0.0000"),
                    narration=f"Allocated cost ({share_pct}%) via {rule.code}",
                )
            )

        if payload.post_gl_reclassification:
            voucher_lines.append(
                VoucherLineInput(
                    ledger_id=src_ledger.id,
                    cost_centre_id=rule.source_cost_centre_id,
                    debit_amount=Decimal("0.0000"),
                    credit_amount=pool_amount,
                    narration=f"Cost pool release via {rule.code} ({batch_number})",
                )
            )
            draft_v = create_draft_voucher(
                db,
                ctx=ctx,
                company=company,
                payload=VoucherCreateRequest(
                    financial_year_id=fy.id,
                    voucher_type="JOURNAL",
                    voucher_date=payload.posting_date,
                    posting_date=payload.posting_date,
                    currency_code=company.base_currency,
                    exchange_rate=Decimal("1.000000"),
                    reference_number=batch_number,
                    reference_date=payload.posting_date,
                    narration=f"Cost Allocation {batch_number}: {rule.name}",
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
                idempotency_key=f"cost-alloc-{batch.id}",
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
            batch.voucher_id = posted_v.id

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="costing.allocation.posted",
            entity_type="cost_allocation_batch",
            entity_id=str(batch.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"batch_number": batch_number, "pool_amount": str(pool_amount)},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return list_allocation_batches(db, ctx=ctx, company=company, batch_id=batch.id)[0]


def list_allocation_batches(
    db: Session, *, ctx: TenantContext, company: Company, batch_id: uuid.UUID | None = None
) -> list[CostAllocationBatchResponse]:
    stmt = (
        select(CostAllocationBatch)
        .options(joinedload(CostAllocationBatch.lines))
        .where(
            CostAllocationBatch.organization_id == ctx.organization.id,
            CostAllocationBatch.company_id == company.id,
        )
        .order_by(CostAllocationBatch.posting_date.desc(), CostAllocationBatch.created_at.desc())
    )
    if batch_id is not None:
        stmt = stmt.where(CostAllocationBatch.id == batch_id)
    batches = list(db.scalars(stmt).unique().all())
    rules = {r.id: r.code for r in db.scalars(select(CostAllocationRule).where(CostAllocationRule.company_id == company.id)).all()}
    centres = {cc.id: cc for cc in db.scalars(select(CostCentre).where(CostCentre.company_id == company.id)).all()}
    return [
        CostAllocationBatchResponse(
            id=b.id,
            company_id=b.company_id,
            financial_year_id=b.financial_year_id,
            rule_id=b.rule_id,
            rule_code=rules.get(b.rule_id, ""),
            batch_number=b.batch_number,
            period_from=b.period_from,
            period_to=b.period_to,
            posting_date=b.posting_date,
            source_ledger_id=b.source_ledger_id,
            source_cost_centre_id=b.source_cost_centre_id,
            total_pool_amount=str(_q4(b.total_pool_amount)),
            status=b.status,
            voucher_id=b.voucher_id,
            reversal_voucher_id=b.reversal_voucher_id,
            notes=b.notes,
            posted_at=b.posted_at,
            lines=[
                CostAllocationLineResponse(
                    id=l.id,
                    target_cost_centre_id=l.target_cost_centre_id,
                    target_cost_centre_code=centres[l.target_cost_centre_id].code,
                    target_cost_centre_name=centres[l.target_cost_centre_id].name,
                    target_ledger_id=l.target_ledger_id,
                    share_percent=str(_q4(l.share_percent)),
                    allocated_amount=str(_q4(l.allocated_amount)),
                )
                for l in b.lines
                if l.target_cost_centre_id in centres
            ],
        )
        for b in batches
    ]


def reverse_allocation_batch(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    batch_id: uuid.UUID,
    reason: str,
    request_id: str | None,
    ip_address: str | None,
) -> CostAllocationBatchResponse:
    batch = db.scalar(
        select(CostAllocationBatch).where(
            CostAllocationBatch.id == batch_id,
            CostAllocationBatch.organization_id == ctx.organization.id,
            CostAllocationBatch.company_id == company.id,
        )
    )
    if batch is None:
        raise AppError(code="ALLOCATION_BATCH_NOT_FOUND", message="Cost allocation batch not found.", status_code=404)
    if batch.status == "REVERSED":
        raise AppError(code="ALREADY_REVERSED", message="Allocation batch already reversed.", status_code=409)

    try:
        if batch.voucher_id is not None:
            rev = reverse_voucher(
                db,
                ctx=ctx,
                company=company,
                voucher_id=batch.voucher_id,
                reversal_date=batch.posting_date,
                reason=reason,
                idempotency_key=f"rev-cost-alloc-{batch.id}",
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )
            batch.reversal_voucher_id = rev.id
        batch.status = "REVERSED"
        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="costing.allocation.reversed",
            entity_type="cost_allocation_batch",
            entity_id=str(batch.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"reason": reason},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return list_allocation_batches(db, ctx=ctx, company=company, batch_id=batch.id)[0]


def create_cost_budget(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: CostBudgetCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> CostBudgetResponse:
    cc = _require_cost_centre(
        db, organization_id=ctx.organization.id, company_id=company.id, cost_centre_id=payload.cost_centre_id
    )
    fy = _resolve_fy(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=payload.financial_year_id,
        session_fy_id=ctx.session.active_financial_year_id,
    )
    clean_code = payload.budget_code.strip().upper()
    if (
        db.scalar(
            select(CostBudget.id).where(
                CostBudget.company_id == company.id,
                CostBudget.financial_year_id == fy.id,
                CostBudget.budget_code == clean_code,
                CostBudget.version == payload.version,
            )
        )
        is not None
    ):
        raise AppError(code="DUPLICATE_BUDGET", message=f"Budget {clean_code} v{payload.version} already exists.", status_code=409)

    total = Decimal("0.0000")
    budget = CostBudget(
        organization_id=ctx.organization.id,
        company_id=company.id,
        financial_year_id=fy.id,
        cost_centre_id=cc.id,
        budget_code=clean_code,
        name=payload.name.strip(),
        version=payload.version,
        status="DRAFT",
        total_budget_amount=Decimal("0.0000"),
        notes=payload.notes,
        created_by_user_id=ctx.user.id,
    )
    db.add(budget)
    db.flush()

    seen_keys: set[tuple[uuid.UUID, int]] = set()
    for l in payload.lines:
        _require_ledger(db, organization_id=ctx.organization.id, company_id=company.id, ledger_id=l.ledger_id)
        key = (l.ledger_id, l.period_month)
        if key in seen_keys:
            raise AppError(code="DUPLICATE_BUDGET_LINE", message="Duplicate (ledger, period_month) line in budget.", status_code=422)
        seen_keys.add(key)
        amt = _q4(l.budgeted_amount)
        total = _q4(total + amt)
        db.add(
            CostBudgetLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                budget_id=budget.id,
                ledger_id=l.ledger_id,
                budget_type=l.budget_type,
                period_month=l.period_month,
                budgeted_amount=amt,
                notes=l.notes,
            )
        )
    budget.total_budget_amount = total

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="costing.budget.created",
        entity_type="cost_budget",
        entity_id=str(budget.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"budget_code": budget.budget_code, "total": str(total)},
    )
    db.commit()
    return list_cost_budgets(db, ctx=ctx, company=company, budget_id=budget.id)[0]


def approve_cost_budget(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    budget_id: uuid.UUID,
    request_id: str | None,
    ip_address: str | None,
) -> CostBudgetResponse:
    budget = db.scalar(
        select(CostBudget).where(
            CostBudget.id == budget_id,
            CostBudget.organization_id == ctx.organization.id,
            CostBudget.company_id == company.id,
        )
    )
    if budget is None:
        raise AppError(code="BUDGET_NOT_FOUND", message="Budget not found.", status_code=404)
    if budget.status != "DRAFT":
        raise AppError(code="INVALID_BUDGET_TRANSITION", message=f"Budget is already {budget.status}.", status_code=409)

    budget.status = "APPROVED"
    budget.approved_by_user_id = ctx.user.id
    budget.approved_at = utcnow()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="costing.budget.approved",
        entity_type="cost_budget",
        entity_id=str(budget.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"budget_code": budget.budget_code, "version": budget.version},
    )
    db.commit()
    return list_cost_budgets(db, ctx=ctx, company=company, budget_id=budget.id)[0]


def list_cost_budgets(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    budget_id: uuid.UUID | None = None,
) -> list[CostBudgetResponse]:
    stmt = (
        select(CostBudget)
        .options(joinedload(CostBudget.lines))
        .where(CostBudget.organization_id == ctx.organization.id, CostBudget.company_id == company.id)
        .order_by(CostBudget.budget_code.asc(), CostBudget.version.desc())
    )
    if financial_year_id is not None:
        stmt = stmt.where(CostBudget.financial_year_id == financial_year_id)
    if budget_id is not None:
        stmt = stmt.where(CostBudget.id == budget_id)
    budgets = list(db.scalars(stmt).unique().all())
    centres = {cc.id: cc for cc in db.scalars(select(CostCentre).where(CostCentre.company_id == company.id)).all()}
    ledgers = {l.id: l for l in db.scalars(select(Ledger).where(Ledger.company_id == company.id)).all()}
    return [
        CostBudgetResponse(
            id=b.id,
            company_id=b.company_id,
            financial_year_id=b.financial_year_id,
            cost_centre_id=b.cost_centre_id,
            cost_centre_code=centres[b.cost_centre_id].code,
            cost_centre_name=centres[b.cost_centre_id].name,
            budget_code=b.budget_code,
            name=b.name,
            version=b.version,
            status=b.status,  # type: ignore[arg-type]
            total_budget_amount=str(_q4(b.total_budget_amount)),
            notes=b.notes,
            approved_at=b.approved_at,
            lines=[
                CostBudgetLineResponse(
                    id=ln.id,
                    ledger_id=ln.ledger_id,
                    ledger_code=ledgers[ln.ledger_id].code,
                    ledger_name=ledgers[ln.ledger_id].name,
                    budget_type=ln.budget_type,  # type: ignore[arg-type]
                    period_month=ln.period_month,
                    budgeted_amount=str(_q4(ln.budgeted_amount)),
                    notes=ln.notes,
                )
                for ln in b.lines
                if ln.ledger_id in ledgers
            ],
        )
        for b in budgets
        if b.cost_centre_id in centres
    ]


def get_project_profitability_report(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    centre_type: str | None = None,
) -> ProjectProfitabilityResponse:
    fy = _resolve_fy(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=financial_year_id,
        session_fy_id=ctx.session.active_financial_year_id,
    )
    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    centres = list(
        db.scalars(
            select(CostCentre)
            .options(joinedload(CostCentre.category))
            .where(CostCentre.organization_id == ctx.organization.id, CostCentre.company_id == company.id)
            .order_by(CostCentre.code.asc())
        ).all()
    )
    profiles = {
        p.cost_centre_id: p
        for p in db.scalars(select(CostCentreProfile).where(CostCentreProfile.company_id == company.id)).all()
    }
    ledger_cls = {
        l_id: cls
        for l_id, cls in db.execute(
            select(Ledger.id, AccountGroup.classification)
            .join(AccountGroup, Ledger.account_group_id == AccountGroup.id)
            .where(Ledger.company_id == company.id)
        ).all()
    }

    # Aggregate GL entries tagged with cost centres
    gl_rows = db.execute(
        select(
            JournalEntry.cost_centre_id,
            JournalEntry.ledger_id,
            func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
            func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            func.count(JournalEntry.id),
        )
        .where(
            JournalEntry.organization_id == ctx.organization.id,
            JournalEntry.company_id == company.id,
            JournalEntry.financial_year_id == fy.id,
            JournalEntry.cost_centre_id.is_not(None),
            JournalEntry.entry_date >= eff_from,
            JournalEntry.entry_date <= eff_to,
        )
        .group_by(JournalEntry.cost_centre_id, JournalEntry.ledger_id)
    ).all()

    # Allocated overhead breakdown from POSTED CostAllocationBatch lines
    alloc_rows = db.execute(
        select(CostAllocationLine.target_cost_centre_id, func.coalesce(func.sum(CostAllocationLine.allocated_amount), 0))
        .join(CostAllocationBatch, CostAllocationLine.batch_id == CostAllocationBatch.id)
        .where(
            CostAllocationBatch.company_id == company.id,
            CostAllocationBatch.financial_year_id == fy.id,
            CostAllocationBatch.status == "POSTED",
            CostAllocationBatch.posting_date >= eff_from,
            CostAllocationBatch.posting_date <= eff_to,
        )
        .group_by(CostAllocationLine.target_cost_centre_id)
    ).all()
    alloc_by_cc = {cc_id: _q4(Decimal(str(amt))) for cc_id, amt in alloc_rows}

    rev_by_cc: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    exp_by_cc: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    cnt_by_cc: dict[uuid.UUID, int] = defaultdict(int)

    for cc_id, l_id, s_dr, s_cr, cnt in gl_rows:
        if cc_id is None:
            continue
        dr = _q4(Decimal(str(s_dr)))
        cr = _q4(Decimal(str(s_cr)))
        cls = ledger_cls.get(l_id, "EXPENSE")
        cnt_by_cc[cc_id] += int(cnt)
        if cls == "INCOME":
            rev_by_cc[cc_id] = _q4(rev_by_cc[cc_id] + (cr - dr))
        elif cls == "EXPENSE":
            exp_by_cc[cc_id] = _q4(exp_by_cc[cc_id] + (dr - cr))

    out_rows: list[ProjectProfitabilityRow] = []
    tot_rev = Decimal("0.0000")
    tot_cost = Decimal("0.0000")

    for cc in centres:
        p = profiles.get(cc.id)
        c_type = p.centre_type if p else "DEPARTMENT"
        if centre_type and c_type != centre_type:
            continue
        rev = rev_by_cc[cc.id]
        gl_exp = exp_by_cc[cc.id]
        alloc_ovh = alloc_by_cc.get(cc.id, Decimal("0.0000"))
        # gl_exp already includes posted GL cost allocations if posted to GL; avoid double-counting by showing allocated_overhead separately & direct_exp = max(0, gl_exp - alloc_ovh)
        direct_exp = _q4(max(Decimal("0.0000"), gl_exp - alloc_ovh))
        total_c = _q4(direct_exp + alloc_ovh) if gl_exp >= alloc_ovh else gl_exp
        net_p = _q4(rev - total_c)
        margin_pct = _q2((net_p / rev) * Decimal("100")) if rev > 0 else Decimal("0.00")
        tot_rev = _q4(tot_rev + rev)
        tot_cost = _q4(tot_cost + total_c)

        out_rows.append(
            ProjectProfitabilityRow(
                cost_centre_id=cc.id,
                cost_centre_code=cc.code,
                cost_centre_name=cc.name,
                category_name=cc.category.name,
                centre_type=c_type,
                project_status=p.project_status if p else "ACTIVE",
                estimated_revenue=str(_q4(p.estimated_revenue)) if p else "0.0000",
                estimated_cost=str(_q4(p.estimated_cost)) if p else "0.0000",
                gl_revenue=str(rev),
                gl_direct_expense=str(direct_exp),
                allocated_overhead=str(alloc_ovh),
                total_cost=str(total_c),
                net_profit=str(net_p),
                margin_percent=str(margin_pct),
                entry_count=cnt_by_cc[cc.id],
            )
        )

    return ProjectProfitabilityResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        from_date=eff_from,
        to_date=eff_to,
        currency_code=company.base_currency,
        rows=out_rows,
        total_revenue=str(tot_rev),
        total_cost=str(tot_cost),
        total_net_profit=str(_q4(tot_rev - tot_cost)),
    )


def get_budget_variance_report(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    cost_centre_id: uuid.UUID | None = None,
    include_draft: bool = False,
) -> BudgetVarianceResponse:
    fy = _resolve_fy(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=financial_year_id,
        session_fy_id=ctx.session.active_financial_year_id,
    )
    stmt = (
        select(CostBudget)
        .options(joinedload(CostBudget.lines))
        .where(
            CostBudget.organization_id == ctx.organization.id,
            CostBudget.company_id == company.id,
            CostBudget.financial_year_id == fy.id,
        )
        .order_by(CostBudget.budget_code.asc(), CostBudget.version.desc())
    )
    if not include_draft:
        stmt = stmt.where(CostBudget.status == "APPROVED")
    else:
        stmt = stmt.where(CostBudget.status != "ARCHIVED")
    if cost_centre_id is not None:
        stmt = stmt.where(CostBudget.cost_centre_id == cost_centre_id)
    budgets = list(db.scalars(stmt).unique().all())

    centres = {cc.id: cc for cc in db.scalars(select(CostCentre).where(CostCentre.company_id == company.id)).all()}
    ledgers = {l.id: l for l in db.scalars(select(Ledger).where(Ledger.company_id == company.id)).all()}

    # Load all FY entries with cost_centre_id so annual & month filtering are exact in Python across Postgres & SQLite
    entries = db.execute(
        select(
            JournalEntry.cost_centre_id,
            JournalEntry.ledger_id,
            JournalEntry.entry_date,
            JournalEntry.base_debit_amount,
            JournalEntry.base_credit_amount,
        ).where(
            JournalEntry.organization_id == ctx.organization.id,
            JournalEntry.company_id == company.id,
            JournalEntry.financial_year_id == fy.id,
            JournalEntry.cost_centre_id.is_not(None),
        )
    ).all()

    annual_net: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = defaultdict(lambda: Decimal("0.0000"))
    monthly_net: dict[tuple[uuid.UUID, uuid.UUID, int], Decimal] = defaultdict(lambda: Decimal("0.0000"))
    for cc_id, l_id, e_date, dr, cr in entries:
        if cc_id is None:
            continue
        delta = _q4(Decimal(str(dr)) - Decimal(str(cr)))
        annual_net[(cc_id, l_id)] = _q4(annual_net[(cc_id, l_id)] + delta)
        monthly_net[(cc_id, l_id, e_date.month)] = _q4(monthly_net[(cc_id, l_id, e_date.month)] + delta)

    rows: list[BudgetVarianceRow] = []
    tot_b = Decimal("0.0000")
    tot_a = Decimal("0.0000")
    tot_v = Decimal("0.0000")

    for b in budgets:
        cc = centres.get(b.cost_centre_id)
        if cc is None:
            continue
        for ln in b.lines:
            led = ledgers.get(ln.ledger_id)
            if led is None:
                continue
            raw_net = (
                annual_net[(b.cost_centre_id, ln.ledger_id)]
                if ln.period_month == 0
                else monthly_net[(b.cost_centre_id, ln.ledger_id, ln.period_month)]
            )
            actual = _q4(-raw_net) if ln.budget_type == "REVENUE" else _q4(raw_net)
            budgeted = _q4(ln.budgeted_amount)
            # Favorable variance positive: Revenue Actual - Budget; Expense/Capital Budget - Actual
            variance = _q4(actual - budgeted) if ln.budget_type == "REVENUE" else _q4(budgeted - actual)
            util = _q2((actual / budgeted) * Decimal("100")) if budgeted > 0 else Decimal("0.00")
            over_budget = actual > budgeted if ln.budget_type != "REVENUE" else actual < budgeted

            tot_b = _q4(tot_b + budgeted)
            tot_a = _q4(tot_a + actual)
            tot_v = _q4(tot_v + variance)

            rows.append(
                BudgetVarianceRow(
                    budget_id=b.id,
                    budget_code=b.budget_code,
                    cost_centre_id=cc.id,
                    cost_centre_code=cc.code,
                    cost_centre_name=cc.name,
                    ledger_id=led.id,
                    ledger_code=led.code,
                    ledger_name=led.name,
                    budget_type=ln.budget_type,  # type: ignore[arg-type]
                    period_month=ln.period_month,
                    budgeted_amount=str(budgeted),
                    actual_amount=str(actual),
                    variance_amount=str(variance),
                    utilization_percent=str(util),
                    over_budget=over_budget,
                )
            )

    return BudgetVarianceResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        currency_code=company.base_currency,
        rows=rows,
        total_budgeted=str(tot_b),
        total_actual=str(tot_a),
        total_variance=str(tot_v),
    )


def get_cost_analysis_report(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> CostAnalysisResponse:
    fy = _resolve_fy(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=financial_year_id,
        session_fy_id=ctx.session.active_financial_year_id,
    )
    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    expense_ledger_ids = {
        l_id
        for (l_id,) in db.execute(
            select(Ledger.id)
            .join(AccountGroup, Ledger.account_group_id == AccountGroup.id)
            .where(Ledger.company_id == company.id, AccountGroup.classification == "EXPENSE")
        ).all()
    }
    categories = {
        c.id: c
        for c in db.scalars(
            select(CostCategory).where(CostCategory.company_id == company.id).order_by(CostCategory.code.asc())
        ).all()
    }
    centre_to_cat = {
        cc.id: cc.category_id
        for cc in db.scalars(select(CostCentre).where(CostCentre.company_id == company.id)).all()
    }
    centres_per_cat: dict[uuid.UUID, int] = defaultdict(int)
    for cat_id in centre_to_cat.values():
        centres_per_cat[cat_id] += 1

    rows = db.execute(
        select(
            JournalEntry.ledger_id,
            JournalEntry.cost_centre_id,
            func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
            func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
        )
        .where(
            JournalEntry.organization_id == ctx.organization.id,
            JournalEntry.company_id == company.id,
            JournalEntry.financial_year_id == fy.id,
            JournalEntry.entry_date >= eff_from,
            JournalEntry.entry_date <= eff_to,
        )
        .group_by(JournalEntry.ledger_id, JournalEntry.cost_centre_id)
    ).all()

    total_exp = Decimal("0.0000")
    alloc_exp = Decimal("0.0000")
    cat_dr: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    cat_cr: dict[uuid.UUID, Decimal] = defaultdict(lambda: Decimal("0.0000"))

    for l_id, cc_id, s_dr, s_cr in rows:
        if l_id not in expense_ledger_ids:
            continue
        dr = _q4(Decimal(str(s_dr)))
        cr = _q4(Decimal(str(s_cr)))
        net = _q4(dr - cr)
        total_exp = _q4(total_exp + net)
        if cc_id is not None and cc_id in centre_to_cat:
            cat_id = centre_to_cat[cc_id]
            alloc_exp = _q4(alloc_exp + net)
            cat_dr[cat_id] = _q4(cat_dr[cat_id] + dr)
            cat_cr[cat_id] = _q4(cat_cr[cat_id] + cr)

    unalloc_exp = _q4(total_exp - alloc_exp)
    cat_rows = []
    for cat_id, cat in categories.items():
        dr = cat_dr[cat_id]
        cr = cat_cr[cat_id]
        net = _q4(dr - cr)
        share = _q2((net / total_exp) * Decimal("100")) if total_exp > 0 else Decimal("0.00")
        cat_rows.append(
            CostAnalysisCategoryRow(
                category_id=cat.id,
                category_code=cat.code,
                category_name=cat.name,
                centre_count=centres_per_cat[cat_id],
                total_debit=str(dr),
                total_credit=str(cr),
                net_expense=str(net),
                share_percent=str(share),
            )
        )

    return CostAnalysisResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        from_date=eff_from,
        to_date=eff_to,
        currency_code=company.base_currency,
        total_gl_expense=str(total_exp),
        allocated_gl_expense=str(alloc_exp),
        unallocated_gl_expense=str(unalloc_exp),
        categories=cat_rows,
    )
