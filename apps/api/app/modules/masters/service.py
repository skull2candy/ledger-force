"""Business logic for Accounting Masters with strict tenant & accounting invariants."""

import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import io
import math
import re
import uuid

from fastapi import status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.modules.companies.models import Company, FinancialYear
from app.modules.masters.models import (
    AccountGroup,
    CostCategory,
    CostCentre,
    Ledger,
    LedgerOpeningBalance,
)
from app.modules.masters.schemas import (
    ALLOWED_LEDGER_TYPES_BY_CLASSIFICATION,
    CLASSIFICATION_TO_NATURE,
    AccountGroupCreateRequest,
    AccountGroupUpdateRequest,
    CostCategoryCreateRequest,
    CostCentreCreateRequest,
    CostCentreUpdateRequest,
    LedgerCreateRequest,
    LedgerImportResponse,
    LedgerImportRowInput,
    LedgerImportRowResult,
    LedgerUpdateRequest,
    OpeningBalanceInput,
    OpeningBalanceMigrationResponse,
)

CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,32}$")

# Standard Chart of Accounts primary groups & subgroups (code, name, classification, parent_code, affects_gp, sort_order)
STANDARD_ACCOUNT_GROUPS: tuple[tuple[str, str, str, str | None, bool, int], ...] = (
    ("AST", "Assets", "ASSET", None, False, 10),
    ("CUR_AST", "Current Assets", "ASSET", "AST", False, 11),
    ("CASH", "Cash-in-Hand", "ASSET", "CUR_AST", False, 12),
    ("BANK", "Bank Accounts", "ASSET", "CUR_AST", False, 13),
    ("DEBTORS", "Sundry Debtors", "ASSET", "CUR_AST", False, 14),
    ("ADVANCES", "Deposits & Advances", "ASSET", "CUR_AST", False, 15),
    ("ITC", "Input Tax Credit", "ASSET", "CUR_AST", False, 16),
    ("FIX_AST", "Fixed Assets", "ASSET", "AST", False, 17),
    ("LIA", "Liabilities", "LIABILITY", None, False, 20),
    ("CUR_LIA", "Current Liabilities", "LIABILITY", "LIA", False, 21),
    ("CREDITORS", "Sundry Creditors", "LIABILITY", "CUR_LIA", False, 22),
    ("TAX_LIA", "Duties & Taxes", "LIABILITY", "CUR_LIA", False, 23),
    ("PROVISIONS", "Provisions", "LIABILITY", "CUR_LIA", False, 24),
    ("LT_LIA", "Long-Term Liabilities", "LIABILITY", "LIA", False, 25),
    ("EQT", "Equity", "EQUITY", None, False, 30),
    ("CAPITAL", "Capital Account", "EQUITY", "EQT", False, 31),
    ("RESERVES", "Reserves & Surplus", "EQUITY", "EQT", False, 32),
    ("INC", "Income", "INCOME", None, False, 40),
    ("DIR_INC", "Direct Income", "INCOME", "INC", True, 41),
    ("SALES", "Sales Accounts", "INCOME", "DIR_INC", True, 42),
    ("IND_INC", "Indirect Income", "INCOME", "INC", False, 43),
    ("EXP", "Expenses", "EXPENSE", None, False, 50),
    ("DIR_EXP", "Direct Expenses", "EXPENSE", "EXP", True, 51),
    ("PURCHASE", "Purchase Accounts", "EXPENSE", "DIR_EXP", True, 52),
    ("IND_EXP", "Indirect Expenses", "EXPENSE", "EXP", False, 53),
)


def seed_default_account_groups(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
) -> int:
    """Idempotently seed standard accounting groups and subgroups for a company."""
    existing_by_code = {
        g.code: g
        for g in db.scalars(
            select(AccountGroup).where(
                AccountGroup.organization_id == organization_id,
                AccountGroup.company_id == company_id,
            )
        ).all()
    }
    created_count = 0
    for code, name, classification, parent_code, affects_gp, sort_order in STANDARD_ACCOUNT_GROUPS:
        if code in existing_by_code:
            continue
        parent = existing_by_code.get(parent_code) if parent_code else None
        group = AccountGroup(
            organization_id=organization_id,
            company_id=company_id,
            parent_id=parent.id if parent else None,
            code=code,
            name=name,
            classification=classification,
            nature=CLASSIFICATION_TO_NATURE[classification],
            affects_gross_profit=affects_gp,
            is_system=True,
            is_active=True,
            sort_order=sort_order,
        )
        db.add(group)
        db.flush()
        existing_by_code[code] = group
        created_count += 1
    return created_count


def list_account_groups(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    classification: str | None = None,
    include_inactive: bool = True,
) -> list[AccountGroup]:
    """Return company account groups ordered deterministically."""
    stmt = select(AccountGroup).where(
        AccountGroup.organization_id == organization_id,
        AccountGroup.company_id == company_id,
    )
    if classification:
        stmt = stmt.where(AccountGroup.classification == classification.upper())
    if not include_inactive:
        stmt = stmt.where(AccountGroup.is_active.is_(True))
    return list(
        db.scalars(stmt.order_by(AccountGroup.sort_order.asc(), AccountGroup.name.asc())).all()
    )


def create_account_group(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: AccountGroupCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> AccountGroup:
    """Create a custom account group or subgroup enforcing parent classification inheritance."""
    clean_name = payload.name.strip()
    if (
        db.scalar(
            select(AccountGroup.id).where(
                AccountGroup.company_id == company.id,
                AccountGroup.code == payload.code,
            )
        )
        is not None
    ):
        raise AppError(
            code="DUPLICATE_ACCOUNT_GROUP_CODE",
            message=f"Account group code '{payload.code}' already exists in this company.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if (
        db.scalar(
            select(AccountGroup.id).where(
                AccountGroup.company_id == company.id,
                func.lower(AccountGroup.name) == clean_name.lower(),
            )
        )
        is not None
    ):
        raise AppError(
            code="DUPLICATE_ACCOUNT_GROUP_NAME",
            message=f"Account group '{clean_name}' already exists in this company.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if payload.parent_id is not None:
        parent = db.scalar(
            select(AccountGroup).where(
                AccountGroup.id == payload.parent_id,
                AccountGroup.organization_id == ctx.organization.id,
                AccountGroup.company_id == company.id,
            )
        )
        if parent is None:
            raise AppError(
                code="PARENT_GROUP_NOT_FOUND",
                message="Parent account group not found in this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if parent.classification != payload.classification:
            raise AppError(
                code="INVALID_ACCOUNT_CLASSIFICATION",
                message=(
                    f"Subgroup classification '{payload.classification}' must match "
                    f"parent classification '{parent.classification}'."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

    group = AccountGroup(
        organization_id=ctx.organization.id,
        company_id=company.id,
        parent_id=payload.parent_id,
        code=payload.code,
        name=clean_name,
        classification=payload.classification,
        nature=CLASSIFICATION_TO_NATURE[payload.classification],
        affects_gross_profit=payload.affects_gross_profit,
        is_system=False,
        is_active=True,
        sort_order=payload.sort_order,
    )
    db.add(group)
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="account_group.created",
        entity_type="account_group",
        entity_id=str(group.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "code": group.code,
            "name": group.name,
            "classification": group.classification,
            "nature": group.nature,
        },
    )
    db.commit()
    db.refresh(group)
    return group


def update_account_group(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    group_id: uuid.UUID,
    payload: AccountGroupUpdateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> AccountGroup:
    """Controlled update of a company account group."""
    group = db.scalar(
        select(AccountGroup).where(
            AccountGroup.id == group_id,
            AccountGroup.organization_id == ctx.organization.id,
            AccountGroup.company_id == company.id,
        )
    )
    if group is None:
        raise AppError(
            code="ACCOUNT_GROUP_NOT_FOUND",
            message="Account group not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if payload.is_active is False and group.is_system:
        raise AppError(
            code="SYSTEM_GROUP_PROTECTED",
            message="Standard system account groups cannot be deactivated.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if payload.name is not None:
        clean_name = payload.name.strip()
        conflict = db.scalar(
            select(AccountGroup.id).where(
                AccountGroup.company_id == company.id,
                AccountGroup.id != group.id,
                func.lower(AccountGroup.name) == clean_name.lower(),
            )
        )
        if conflict is not None:
            raise AppError(
                code="DUPLICATE_ACCOUNT_GROUP_NAME",
                message=f"Account group '{clean_name}' already exists in this company.",
                status_code=status.HTTP_409_CONFLICT,
            )
        group.name = clean_name

    if payload.affects_gross_profit is not None:
        group.affects_gross_profit = payload.affects_gross_profit
    if payload.is_active is not None:
        group.is_active = payload.is_active
    if payload.sort_order is not None:
        group.sort_order = payload.sort_order

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="account_group.updated",
        entity_type="account_group",
        entity_id=str(group.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": group.code, "name": group.name, "is_active": group.is_active},
    )
    db.commit()
    db.refresh(group)
    return group


def _resolve_open_financial_year(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    requested_fy_id: uuid.UUID | None,
    session_fy_id: uuid.UUID | None,
) -> FinancialYear:
    """Resolve target financial year for opening balance writes and ensure it is OPEN."""
    target_id = requested_fy_id or session_fy_id
    if target_id is not None:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.id == target_id,
                FinancialYear.organization_id == organization_id,
                FinancialYear.company_id == company_id,
            )
        )
        if fy is None:
            raise AppError(
                code="FINANCIAL_YEAR_NOT_FOUND",
                message="Financial year not found for this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
    else:
        fy = db.scalar(
            select(FinancialYear)
            .where(
                FinancialYear.organization_id == organization_id,
                FinancialYear.company_id == company_id,
            )
            .order_by(FinancialYear.is_default.desc(), FinancialYear.start_date.desc())
        )
        if fy is None:
            raise AppError(
                code="FINANCIAL_YEAR_REQUIRED",
                message="Create a financial year for this company before setting opening balances.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    if fy.status != "OPEN":
        raise AppError(
            code="FINANCIAL_YEAR_NOT_OPEN",
            message=f"Opening balances cannot be modified because '{fy.label}' is {fy.status}.",
            status_code=status.HTTP_409_CONFLICT,
        )
    return fy


def _validate_ledger_type_for_group(ledger_type: str, group: AccountGroup) -> None:
    allowed = ALLOWED_LEDGER_TYPES_BY_CLASSIFICATION.get(group.classification, frozenset())
    if ledger_type not in allowed:
        raise AppError(
            code="INVALID_LEDGER_TYPE",
            message=(
                f"Ledger type '{ledger_type}' is invalid for account group '{group.name}' "
                f"({group.classification})."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )


def _upsert_opening_balance(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    fy: FinancialYear,
    ledger: Ledger,
    ob: OpeningBalanceInput,
    user_id: uuid.UUID,
    source: str = "MANUAL",
) -> LedgerOpeningBalance:
    existing = db.scalar(
        select(LedgerOpeningBalance).where(
            LedgerOpeningBalance.financial_year_id == fy.id,
            LedgerOpeningBalance.ledger_id == ledger.id,
        )
    )
    quantized = ob.amount.quantize(Decimal("0.0001"))
    if existing is None:
        record = LedgerOpeningBalance(
            organization_id=organization_id,
            company_id=company_id,
            financial_year_id=fy.id,
            ledger_id=ledger.id,
            amount=quantized,
            direction=ob.direction,
            source=source,
            effective_date=fy.start_date,
            created_by_user_id=user_id,
        )
        db.add(record)
        db.flush()
        return record

    existing.amount = quantized
    existing.direction = ob.direction
    existing.source = source
    db.flush()
    return existing


def create_ledger(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: LedgerCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> tuple[Ledger, LedgerOpeningBalance | None]:
    """Create a company-specific ledger and optional opening balance atomically."""
    group = db.scalar(
        select(AccountGroup).where(
            AccountGroup.id == payload.account_group_id,
            AccountGroup.organization_id == ctx.organization.id,
            AccountGroup.company_id == company.id,
        )
    )
    if group is None:
        raise AppError(
            code="ACCOUNT_GROUP_NOT_FOUND",
            message="Account group not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not group.is_active:
        raise AppError(
            code="ACCOUNT_GROUP_INACTIVE",
            message="Cannot assign a ledger to an inactive account group.",
            status_code=status.HTTP_409_CONFLICT,
        )

    _validate_ledger_type_for_group(payload.ledger_type, group)

    clean_name = payload.name.strip()
    if (
        db.scalar(
            select(Ledger.id).where(
                Ledger.company_id == company.id,
                Ledger.code == payload.code,
            )
        )
        is not None
    ):
        raise AppError(
            code="DUPLICATE_LEDGER_CODE",
            message=f"Ledger code '{payload.code}' already exists in this company.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if (
        db.scalar(
            select(Ledger.id).where(
                Ledger.company_id == company.id,
                func.lower(Ledger.name) == clean_name.lower(),
            )
        )
        is not None
    ):
        raise AppError(
            code="DUPLICATE_LEDGER_NAME",
            message=f"Ledger '{clean_name}' already exists in this company.",
            status_code=status.HTTP_409_CONFLICT,
        )

    ledger = Ledger(
        organization_id=ctx.organization.id,
        company_id=company.id,
        account_group_id=group.id,
        code=payload.code,
        name=clean_name,
        ledger_type=payload.ledger_type,
        status="ACTIVE",
        is_active=True,
        currency_code=payload.currency_code,
        allow_cost_centre=payload.allow_cost_centre,
        maintain_bill_by_bill=payload.maintain_bill_by_bill,
        credit_limit=payload.credit_limit,
        credit_days=payload.credit_days,
        tax_registration_id=(
            payload.tax_registration_id.strip().upper()
            if payload.tax_registration_id
            else None
        ),
        pan=payload.pan.strip().upper() if payload.pan else None,
        bank_account_number=(
            payload.bank_account_number.strip() if payload.bank_account_number else None
        ),
        bank_ifsc=payload.bank_ifsc.strip().upper() if payload.bank_ifsc else None,
        bank_name=payload.bank_name.strip() if payload.bank_name else None,
        tax_category=payload.tax_category.strip().upper() if payload.tax_category else None,
        tax_rate=payload.tax_rate,
        notes=payload.notes.strip() if payload.notes else None,
        version=1,
    )
    db.add(ledger)
    db.flush()

    ob_record: LedgerOpeningBalance | None = None
    if payload.opening_balance is not None:
        fy = _resolve_open_financial_year(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            requested_fy_id=payload.opening_balance.financial_year_id,
            session_fy_id=ctx.financial_year.id if ctx.financial_year else None,
        )
        ob_record = _upsert_opening_balance(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            fy=fy,
            ledger=ledger,
            ob=payload.opening_balance,
            user_id=ctx.user.id,
            source="MANUAL",
        )

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="ledger.created",
        entity_type="ledger",
        entity_id=str(ledger.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "code": ledger.code,
            "name": ledger.name,
            "ledger_type": ledger.ledger_type,
            "account_group": group.code,
            "opening_amount": str(ob_record.amount) if ob_record else "0.0000",
            "opening_direction": ob_record.direction if ob_record else None,
        },
    )
    db.commit()
    db.refresh(ledger)
    return ledger, ob_record


def update_ledger(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    ledger_id: uuid.UUID,
    payload: LedgerUpdateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> tuple[Ledger, LedgerOpeningBalance | None]:
    """Perform a controlled edit on a ledger master with audit diffing."""
    ledger = db.scalar(
        select(Ledger)
        .options(joinedload(Ledger.account_group))
        .where(
            Ledger.id == ledger_id,
            Ledger.organization_id == ctx.organization.id,
            Ledger.company_id == company.id,
        )
    )
    if ledger is None:
        raise AppError(
            code="LEDGER_NOT_FOUND",
            message="Ledger not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if ledger.status == "ARCHIVED":
        raise AppError(
            code="LEDGER_ARCHIVED",
            message="Archived ledgers cannot be edited until reactivated.",
            status_code=status.HTTP_409_CONFLICT,
        )

    target_group = ledger.account_group
    if payload.account_group_id is not None and payload.account_group_id != ledger.account_group_id:
        candidate_group = db.scalar(
            select(AccountGroup).where(
                AccountGroup.id == payload.account_group_id,
                AccountGroup.organization_id == ctx.organization.id,
                AccountGroup.company_id == company.id,
                AccountGroup.is_active.is_(True),
            )
        )
        if candidate_group is None:
            raise AppError(
                code="ACCOUNT_GROUP_NOT_FOUND",
                message="Target account group not found or inactive.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        has_opening_balance = (
            db.scalar(
                select(LedgerOpeningBalance.id).where(
                    LedgerOpeningBalance.ledger_id == ledger.id,
                    LedgerOpeningBalance.amount > Decimal("0"),
                )
            )
            is not None
        )
        if has_opening_balance and candidate_group.classification != ledger.account_group.classification:
            raise AppError(
                code="CONTROLLED_EDIT_BLOCKED",
                message=(
                    "Cannot change primary classification of a ledger that has non-zero "
                    "opening balances; adjust or zero the opening balance first."
                ),
                status_code=status.HTTP_409_CONFLICT,
            )
        target_group = candidate_group

    next_type = payload.ledger_type or ledger.ledger_type
    _validate_ledger_type_for_group(next_type, target_group)

    changes: dict[str, dict[str, object]] = {}

    if payload.name is not None:
        clean_name = payload.name.strip()
        if clean_name != ledger.name:
            dup = db.scalar(
                select(Ledger.id).where(
                    Ledger.company_id == company.id,
                    Ledger.id != ledger.id,
                    func.lower(Ledger.name) == clean_name.lower(),
                )
            )
            if dup is not None:
                raise AppError(
                    code="DUPLICATE_LEDGER_NAME",
                    message=f"Ledger '{clean_name}' already exists in this company.",
                    status_code=status.HTTP_409_CONFLICT,
                )
            changes["name"] = {"from": ledger.name, "to": clean_name}
            ledger.name = clean_name

    if target_group.id != ledger.account_group_id:
        changes["account_group_id"] = {
            "from": str(ledger.account_group_id),
            "to": str(target_group.id),
        }
        ledger.account_group_id = target_group.id
        ledger.account_group = target_group

    if next_type != ledger.ledger_type:
        changes["ledger_type"] = {"from": ledger.ledger_type, "to": next_type}
        ledger.ledger_type = next_type

    for field_name in (
        "allow_cost_centre",
        "maintain_bill_by_bill",
        "credit_limit",
        "credit_days",
        "tax_registration_id",
        "pan",
        "bank_account_number",
        "bank_ifsc",
        "bank_name",
        "tax_category",
        "tax_rate",
        "notes",
    ):
        val = getattr(payload, field_name)
        if val is not None:
            if field_name in ("tax_registration_id", "pan", "bank_ifsc", "tax_category"):
                val = val.strip().upper() or None
            elif isinstance(val, str):
                val = val.strip() or None
            setattr(ledger, field_name, val)

    ob_record: LedgerOpeningBalance | None = None
    if payload.opening_balance is not None:
        fy = _resolve_open_financial_year(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            requested_fy_id=payload.opening_balance.financial_year_id,
            session_fy_id=ctx.financial_year.id if ctx.financial_year else None,
        )
        ob_record = _upsert_opening_balance(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            fy=fy,
            ledger=ledger,
            ob=payload.opening_balance,
            user_id=ctx.user.id,
            source="MANUAL",
        )
        changes["opening_balance"] = {
            "fy": fy.label,
            "amount": str(ob_record.amount),
            "direction": ob_record.direction,
        }
    else:
        target_fy_id = ctx.financial_year.id if ctx.financial_year else None
        if target_fy_id is not None:
            ob_record = db.scalar(
                select(LedgerOpeningBalance).where(
                    LedgerOpeningBalance.financial_year_id == target_fy_id,
                    LedgerOpeningBalance.ledger_id == ledger.id,
                )
            )

    ledger.version += 1

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="ledger.updated",
        entity_type="ledger",
        entity_id=str(ledger.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": ledger.code, "version": ledger.version, "changes": changes},
    )
    db.commit()
    db.refresh(ledger)
    return ledger, ob_record


def transition_ledger_status(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    ledger_id: uuid.UUID,
    new_status: str,
    request_id: str | None,
    ip_address: str | None,
) -> Ledger:
    """Controlled activation, deactivation, or archival of a ledger."""
    ledger = db.scalar(
        select(Ledger)
        .options(joinedload(Ledger.account_group))
        .where(
            Ledger.id == ledger_id,
            Ledger.organization_id == ctx.organization.id,
            Ledger.company_id == company.id,
        )
    )
    if ledger is None:
        raise AppError(
            code="LEDGER_NOT_FOUND",
            message="Ledger not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    previous_status = ledger.status
    ledger.status = new_status
    ledger.is_active = new_status == "ACTIVE"
    if new_status == "ACTIVE":
        ledger.deactivated_at = None
        ledger.deactivated_by_user_id = None
    else:
        ledger.deactivated_at = utcnow()
        ledger.deactivated_by_user_id = ctx.user.id

    ledger.version += 1

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="ledger.status_changed",
        entity_type="ledger",
        entity_id=str(ledger.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "code": ledger.code,
            "from": previous_status,
            "to": new_status,
            "version": ledger.version,
        },
    )
    db.commit()
    db.refresh(ledger)
    return ledger


@dataclass(slots=True)
class LedgerListResult:
    """Internal query result holding paginated ledgers and FY opening balance totals."""

    items: list[tuple[Ledger, LedgerOpeningBalance | None]]
    total: int
    page: int
    page_size: int
    total_pages: int
    financial_year_id: uuid.UUID | None
    total_debit: Decimal
    total_credit: Decimal


def list_ledgers(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    search: str | None = None,
    classification: str | None = None,
    ledger_type: str | None = None,
    account_group_id: uuid.UUID | None = None,
    ledger_status: str | None = None,
    financial_year_id: uuid.UUID | None = None,
    sort_by: str = "code",
    sort_order: str = "asc",
    page: int = 1,
    page_size: int = 25,
) -> LedgerListResult:
    """Search, filter, sort, and paginate ledgers with exact Decimal opening balance totals."""
    resolved_fy_id = financial_year_id or (ctx.financial_year.id if ctx.financial_year else None)
    if resolved_fy_id is not None:
        fy_exists = db.scalar(
            select(FinancialYear.id).where(
                FinancialYear.id == resolved_fy_id,
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
        )
        if fy_exists is None:
            raise AppError(
                code="FINANCIAL_YEAR_NOT_FOUND",
                message="Financial year not found for this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
    else:
        default_fy = db.scalar(
            select(FinancialYear)
            .where(
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
            .order_by(FinancialYear.is_default.desc(), FinancialYear.start_date.desc())
        )
        resolved_fy_id = default_fy.id if default_fy is not None else None

    filters = [
        Ledger.organization_id == ctx.organization.id,
        Ledger.company_id == company.id,
    ]
    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(Ledger.code).like(term),
                func.lower(Ledger.name).like(term),
                func.lower(func.coalesce(Ledger.tax_registration_id, "")).like(term),
            )
        )
    if classification:
        filters.append(AccountGroup.classification == classification.upper())
    if ledger_type:
        filters.append(Ledger.ledger_type == ledger_type.upper())
    if account_group_id:
        filters.append(Ledger.account_group_id == account_group_id)
    if ledger_status:
        filters.append(Ledger.status == ledger_status.upper())

    total = int(
        db.scalar(
            select(func.count(Ledger.id))
            .join(AccountGroup, AccountGroup.id == Ledger.account_group_id)
            .where(*filters)
        )
        or 0
    )

    sort_col_map = {
        "code": Ledger.code,
        "name": Ledger.name,
        "ledger_type": Ledger.ledger_type,
        "status": Ledger.status,
        "created_at": Ledger.created_at,
    }
    sort_col = sort_col_map.get(sort_by, Ledger.code)
    order_expr = desc(sort_col) if sort_order.lower() == "desc" else asc(sort_col)

    rows = list(
        db.scalars(
            select(Ledger)
            .join(AccountGroup, AccountGroup.id == Ledger.account_group_id)
            .options(joinedload(Ledger.account_group))
            .where(*filters)
            .order_by(order_expr, Ledger.code.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )

    ob_by_ledger: dict[uuid.UUID, LedgerOpeningBalance] = {}
    if resolved_fy_id is not None and rows:
        ledger_ids = [r.id for r in rows]
        ob_rows = list(
            db.scalars(
                select(LedgerOpeningBalance).where(
                    LedgerOpeningBalance.financial_year_id == resolved_fy_id,
                    LedgerOpeningBalance.ledger_id.in_(ledger_ids),
                )
            ).all()
        )
        ob_by_ledger = {ob.ledger_id: ob for ob in ob_rows}

    total_debit = Decimal("0.0000")
    total_credit = Decimal("0.0000")
    if resolved_fy_id is not None:
        all_obs = db.execute(
            select(LedgerOpeningBalance.direction, func.coalesce(func.sum(LedgerOpeningBalance.amount), 0))
            .where(
                LedgerOpeningBalance.organization_id == ctx.organization.id,
                LedgerOpeningBalance.company_id == company.id,
                LedgerOpeningBalance.financial_year_id == resolved_fy_id,
            )
            .group_by(LedgerOpeningBalance.direction)
        ).all()
        for direction, total_amt in all_obs:
            dec_amt = Decimal(str(total_amt)).quantize(Decimal("0.0001"))
            if direction == "DEBIT":
                total_debit = dec_amt
            elif direction == "CREDIT":
                total_credit = dec_amt

    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return LedgerListResult(
        items=[(row, ob_by_ledger.get(row.id)) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        financial_year_id=resolved_fy_id,
        total_debit=total_debit,
        total_credit=total_credit,
    )


def migrate_opening_balances(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    target_fy_id: uuid.UUID,
    source_fy_id: uuid.UUID,
    overwrite_existing: bool,
    request_id: str | None,
    ip_address: str | None,
) -> OpeningBalanceMigrationResponse:
    """Carry forward opening balances from one financial year to another atomically."""
    if source_fy_id == target_fy_id:
        raise AppError(
            code="INVALID_MIGRATION_TARGET",
            message="Source and target financial years must be different.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    source_fy = db.scalar(
        select(FinancialYear).where(
            FinancialYear.id == source_fy_id,
            FinancialYear.organization_id == ctx.organization.id,
            FinancialYear.company_id == company.id,
        )
    )
    target_fy = db.scalar(
        select(FinancialYear).where(
            FinancialYear.id == target_fy_id,
            FinancialYear.organization_id == ctx.organization.id,
            FinancialYear.company_id == company.id,
        )
    )
    if source_fy is None or target_fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message="Source or target financial year not found for this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if target_fy.status != "OPEN":
        raise AppError(
            code="FINANCIAL_YEAR_NOT_OPEN",
            message=f"Target financial year '{target_fy.label}' must be OPEN for migration.",
            status_code=status.HTTP_409_CONFLICT,
        )

    source_balances = list(
        db.scalars(
            select(LedgerOpeningBalance).where(
                LedgerOpeningBalance.organization_id == ctx.organization.id,
                LedgerOpeningBalance.company_id == company.id,
                LedgerOpeningBalance.financial_year_id == source_fy.id,
            )
        ).all()
    )
    existing_target = {
        ob.ledger_id: ob
        for ob in db.scalars(
            select(LedgerOpeningBalance).where(
                LedgerOpeningBalance.organization_id == ctx.organization.id,
                LedgerOpeningBalance.company_id == company.id,
                LedgerOpeningBalance.financial_year_id == target_fy.id,
            )
        ).all()
    }

    migrated_count = 0
    skipped_count = 0
    for src_ob in source_balances:
        existing = existing_target.get(src_ob.ledger_id)
        if existing is not None:
            if not overwrite_existing:
                skipped_count += 1
                continue
            existing.amount = src_ob.amount
            existing.direction = src_ob.direction
            existing.source = "MIGRATED_FY"
            existing.migrated_from_fy_id = source_fy.id
            existing.effective_date = target_fy.start_date
            migrated_count += 1
        else:
            db.add(
                LedgerOpeningBalance(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=target_fy.id,
                    ledger_id=src_ob.ledger_id,
                    amount=src_ob.amount,
                    direction=src_ob.direction,
                    source="MIGRATED_FY",
                    migrated_from_fy_id=source_fy.id,
                    effective_date=target_fy.start_date,
                    created_by_user_id=ctx.user.id,
                )
            )
            migrated_count += 1

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="opening_balance.migrated",
        entity_type="financial_year",
        entity_id=str(target_fy.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "source_fy": source_fy.label,
            "target_fy": target_fy.label,
            "migrated_count": migrated_count,
            "skipped_count": skipped_count,
            "overwrite_existing": overwrite_existing,
        },
    )
    db.commit()
    return OpeningBalanceMigrationResponse(
        source_financial_year_id=source_fy.id,
        target_financial_year_id=target_fy.id,
        migrated_count=migrated_count,
        skipped_count=skipped_count,
    )


def export_ledgers_csv(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
) -> str:
    """Export all company ledgers and their opening balances to RFC-4180 CSV."""
    result = list_ledgers(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        page=1,
        page_size=5000,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "code",
            "name",
            "account_group_code",
            "classification",
            "ledger_type",
            "status",
            "currency_code",
            "allow_cost_centre",
            "maintain_bill_by_bill",
            "tax_registration_id",
            "pan",
            "opening_amount",
            "opening_direction",
        ]
    )
    for ledger, ob in result.items:
        writer.writerow(
            [
                ledger.code,
                ledger.name,
                ledger.account_group.code,
                ledger.account_group.classification,
                ledger.ledger_type,
                ledger.status,
                ledger.currency_code,
                str(ledger.allow_cost_centre).lower(),
                str(ledger.maintain_bill_by_bill).lower(),
                ledger.tax_registration_id or "",
                ledger.pan or "",
                str(ob.amount) if ob else "0.0000",
                ob.direction if ob else ledger.account_group.nature,
            ]
        )
    return buf.getvalue()


def _parse_csv_import_rows(csv_content: str) -> list[LedgerImportRowInput]:
    reader = csv.DictReader(io.StringIO(csv_content.strip()))
    if not reader.fieldnames:
        raise AppError(
            code="INVALID_CSV_HEADER",
            message="CSV file must contain a header row.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    parsed: list[LedgerImportRowInput] = []
    for raw in reader:
        normalized = {k.strip().lower(): (v.strip() if v else "") for k, v in raw.items() if k}
        parsed.append(
            LedgerImportRowInput(
                code=normalized.get("code", ""),
                name=normalized.get("name", ""),
                account_group_code=normalized.get("account_group_code", ""),
                ledger_type=normalized.get("ledger_type") or "GENERAL",
                currency_code=normalized.get("currency_code") or "INR",
                allow_cost_centre=normalized.get("allow_cost_centre", "").lower() == "true",
                maintain_bill_by_bill=normalized.get("maintain_bill_by_bill", "").lower() == "true",
                tax_registration_id=normalized.get("tax_registration_id") or None,
                pan=normalized.get("pan") or None,
                opening_amount=normalized.get("opening_amount") or "0",
                opening_direction=normalized.get("opening_direction") or None,
            )
        )
    return parsed


def import_ledgers(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    dry_run: bool,
    financial_year_id: uuid.UUID | None,
    csv_content: str | None,
    rows: list[LedgerImportRowInput] | None,
    request_id: str | None,
    ip_address: str | None,
) -> LedgerImportResponse:
    """Validate and optionally commit bulk ledger imports atomically."""
    input_rows = _parse_csv_import_rows(csv_content) if csv_content else (rows or [])
    if not input_rows:
        raise AppError(
            code="EMPTY_IMPORT",
            message="No ledger rows provided for import.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    groups_by_code = {
        g.code: g
        for g in db.scalars(
            select(AccountGroup).where(
                AccountGroup.organization_id == ctx.organization.id,
                AccountGroup.company_id == company.id,
                AccountGroup.is_active.is_(True),
            )
        ).all()
    }
    existing_codes = set(
        db.scalars(select(Ledger.code).where(Ledger.company_id == company.id)).all()
    )
    existing_names = {
        n.lower()
        for n in db.scalars(select(Ledger.name).where(Ledger.company_id == company.id)).all()
    }

    seen_codes: set[str] = set()
    seen_names: set[str] = set()
    row_results: list[LedgerImportRowResult] = []
    prepared_records: list[tuple[LedgerImportRowInput, AccountGroup, Decimal, str]] = []

    for idx, row in enumerate(input_rows, start=1):
        errors: list[str] = []
        code = row.code.strip().upper()
        name = row.name.strip()
        group_code = row.account_group_code.strip().upper()
        ledger_type = row.ledger_type.strip().upper()
        currency_code = (row.currency_code or company.base_currency).strip().upper()

        if not CODE_PATTERN.match(code):
            errors.append("Invalid ledger code (2-32 alphanumeric, underscore, or hyphen).")
        elif code in existing_codes or code in seen_codes:
            errors.append(f"Duplicate ledger code '{code}'.")
        seen_codes.add(code)

        if len(name) < 2:
            errors.append("Ledger name must be at least 2 characters.")
        elif name.lower() in existing_names or name.lower() in seen_names:
            errors.append(f"Duplicate ledger name '{name}'.")
        seen_names.add(name.lower())

        group = groups_by_code.get(group_code)
        if group is None:
            errors.append(f"Unknown or inactive account_group_code '{group_code}'.")
        else:
            allowed_types = ALLOWED_LEDGER_TYPES_BY_CLASSIFICATION.get(
                group.classification, frozenset()
            )
            if ledger_type not in allowed_types:
                errors.append(
                    f"Ledger type '{ledger_type}' is incompatible with '{group.classification}'."
                )

        try:
            ob_amount = Decimal(str(row.opening_amount).strip() or "0").quantize(Decimal("0.0001"))
            if ob_amount < Decimal("0"):
                errors.append("Opening amount cannot be negative.")
        except (InvalidOperation, ValueError):
            ob_amount = Decimal("0.0000")
            errors.append("Opening amount is not a valid decimal number.")

        ob_direction = (
            row.opening_direction.strip().upper()
            if row.opening_direction
            else (group.nature if group else "DEBIT")
        )
        if ob_direction not in ("DEBIT", "CREDIT"):
            errors.append("opening_direction must be DEBIT or CREDIT.")

        row_results.append(
            LedgerImportRowResult(
                row_number=idx,
                code=code,
                name=name,
                status="error" if errors else "valid",
                errors=errors,
            )
        )
        if not errors and group is not None:
            prepared_records.append(
                (
                    LedgerImportRowInput(
                        code=code,
                        name=name,
                        account_group_code=group_code,
                        ledger_type=ledger_type,
                        currency_code=currency_code,
                        allow_cost_centre=row.allow_cost_centre,
                        maintain_bill_by_bill=row.maintain_bill_by_bill,
                        tax_registration_id=row.tax_registration_id,
                        pan=row.pan,
                        opening_amount=str(ob_amount),
                        opening_direction=ob_direction,
                    ),
                    group,
                    ob_amount,
                    ob_direction,
                )
            )

    error_rows = sum(1 for r in row_results if r.status == "error")
    valid_rows = len(row_results) - error_rows

    if dry_run:
        return LedgerImportResponse(
            dry_run=True,
            total_rows=len(row_results),
            valid_rows=valid_rows,
            error_rows=error_rows,
            imported_count=0,
            results=row_results,
        )

    if error_rows > 0:
        raise AppError(
            code="IMPORT_VALIDATION_FAILED",
            message=f"Import aborted: {error_rows} row(s) failed validation.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=[r.model_dump() for r in row_results if r.status == "error"],
        )

    needs_fy = any(amt > Decimal("0") for _, _, amt, _ in prepared_records)
    target_fy: FinancialYear | None = None
    if needs_fy or financial_year_id is not None or ctx.financial_year is not None:
        target_fy = _resolve_open_financial_year(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            requested_fy_id=financial_year_id,
            session_fy_id=ctx.financial_year.id if ctx.financial_year else None,
        )

    for row, group, ob_amount, ob_direction in prepared_records:
        ledger = Ledger(
            organization_id=ctx.organization.id,
            company_id=company.id,
            account_group_id=group.id,
            code=row.code,
            name=row.name,
            ledger_type=row.ledger_type,
            status="ACTIVE",
            is_active=True,
            currency_code=row.currency_code,
            allow_cost_centre=row.allow_cost_centre,
            maintain_bill_by_bill=row.maintain_bill_by_bill,
            tax_registration_id=(
                row.tax_registration_id.strip().upper() if row.tax_registration_id else None
            ),
            pan=row.pan.strip().upper() if row.pan else None,
            version=1,
        )
        db.add(ledger)
        db.flush()

        if target_fy is not None and ob_amount > Decimal("0"):
            db.add(
                LedgerOpeningBalance(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=target_fy.id,
                    ledger_id=ledger.id,
                    amount=ob_amount,
                    direction=ob_direction,
                    source="IMPORTED",
                    effective_date=target_fy.start_date,
                    created_by_user_id=ctx.user.id,
                )
            )

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="ledger.imported",
        entity_type="ledger",
        request_id=request_id,
        ip_address=ip_address,
        metadata={"imported_count": len(prepared_records)},
    )
    db.commit()

    return LedgerImportResponse(
        dry_run=False,
        total_rows=len(row_results),
        valid_rows=valid_rows,
        error_rows=0,
        imported_count=len(prepared_records),
        results=row_results,
    )


def create_cost_category(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: CostCategoryCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> CostCategory:
    """Create a company-scoped cost category."""
    clean_name = payload.name.strip()
    if (
        db.scalar(
            select(CostCategory.id).where(
                CostCategory.company_id == company.id,
                CostCategory.code == payload.code,
            )
        )
        is not None
    ):
        raise AppError(
            code="DUPLICATE_COST_CATEGORY_CODE",
            message=f"Cost category code '{payload.code}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if (
        db.scalar(
            select(CostCategory.id).where(
                CostCategory.company_id == company.id,
                func.lower(CostCategory.name) == clean_name.lower(),
            )
        )
        is not None
    ):
        raise AppError(
            code="DUPLICATE_COST_CATEGORY_NAME",
            message=f"Cost category '{clean_name}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    cat = CostCategory(
        organization_id=ctx.organization.id,
        company_id=company.id,
        code=payload.code,
        name=clean_name,
        allocate_revenue=payload.allocate_revenue,
        allocate_non_revenue=payload.allocate_non_revenue,
        is_active=True,
    )
    db.add(cat)
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="cost_category.created",
        entity_type="cost_category",
        entity_id=str(cat.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": cat.code, "name": cat.name},
    )
    db.commit()
    db.refresh(cat)
    return cat


def create_cost_centre(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: CostCentreCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> CostCentre:
    """Create a cost centre under a verified category and optional parent within the same company."""
    category = db.scalar(
        select(CostCategory).where(
            CostCategory.id == payload.category_id,
            CostCategory.organization_id == ctx.organization.id,
            CostCategory.company_id == company.id,
            CostCategory.is_active.is_(True),
        )
    )
    if category is None:
        raise AppError(
            code="COST_CATEGORY_NOT_FOUND",
            message="Cost category not found or inactive in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if payload.parent_id is not None:
        parent = db.scalar(
            select(CostCentre).where(
                CostCentre.id == payload.parent_id,
                CostCentre.organization_id == ctx.organization.id,
                CostCentre.company_id == company.id,
            )
        )
        if parent is None:
            raise AppError(
                code="PARENT_COST_CENTRE_NOT_FOUND",
                message="Parent cost centre not found in this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if parent.category_id != category.id:
            raise AppError(
                code="COST_CENTRE_CATEGORY_MISMATCH",
                message="Child cost centre must belong to the same category as its parent.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

    clean_name = payload.name.strip()
    if (
        db.scalar(
            select(CostCentre.id).where(
                CostCentre.company_id == company.id,
                CostCentre.code == payload.code,
            )
        )
        is not None
    ):
        raise AppError(
            code="DUPLICATE_COST_CENTRE_CODE",
            message=f"Cost centre code '{payload.code}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if (
        db.scalar(
            select(CostCentre.id).where(
                CostCentre.company_id == company.id,
                func.lower(CostCentre.name) == clean_name.lower(),
            )
        )
        is not None
    ):
        raise AppError(
            code="DUPLICATE_COST_CENTRE_NAME",
            message=f"Cost centre '{clean_name}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    cc = CostCentre(
        organization_id=ctx.organization.id,
        company_id=company.id,
        category_id=category.id,
        parent_id=payload.parent_id,
        code=payload.code,
        name=clean_name,
        is_active=True,
    )
    db.add(cc)
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="cost_centre.created",
        entity_type="cost_centre",
        entity_id=str(cc.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": cc.code, "name": cc.name, "category_code": category.code},
    )
    db.commit()
    db.refresh(cc)
    return cc


def update_cost_centre(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    cost_centre_id: uuid.UUID,
    payload: CostCentreUpdateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> CostCentre:
    """Controlled update of a cost centre."""
    cc = db.scalar(
        select(CostCentre)
        .options(joinedload(CostCentre.category))
        .where(
            CostCentre.id == cost_centre_id,
            CostCentre.organization_id == ctx.organization.id,
            CostCentre.company_id == company.id,
        )
    )
    if cc is None:
        raise AppError(
            code="COST_CENTRE_NOT_FOUND",
            message="Cost centre not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if payload.name is not None:
        clean_name = payload.name.strip()
        dup = db.scalar(
            select(CostCentre.id).where(
                CostCentre.company_id == company.id,
                CostCentre.id != cc.id,
                func.lower(CostCentre.name) == clean_name.lower(),
            )
        )
        if dup is not None:
            raise AppError(
                code="DUPLICATE_COST_CENTRE_NAME",
                message=f"Cost centre '{clean_name}' already exists.",
                status_code=status.HTTP_409_CONFLICT,
            )
        cc.name = clean_name
    if payload.is_active is not None:
        cc.is_active = payload.is_active

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="cost_centre.updated",
        entity_type="cost_centre",
        entity_id=str(cc.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"code": cc.code, "name": cc.name, "is_active": cc.is_active},
    )
    db.commit()
    db.refresh(cc)
    return cc
