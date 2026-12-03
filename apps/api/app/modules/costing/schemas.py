"""Pydantic schemas for Cost Accounting, Allocations, Budgets, Project Profitability & Variance."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

CentreType = Literal["DEPARTMENT", "PROJECT", "JOB", "PRODUCT_LINE", "BRANCH"]
ProjectStatus = Literal["PLANNED", "ACTIVE", "ON_HOLD", "COMPLETED", "CANCELLED"]
AllocationBasis = Literal["PERCENTAGE", "FIXED_WEIGHT"]
BudgetType = Literal["EXPENSE", "REVENUE", "CAPITAL"]
BudgetStatus = Literal["DRAFT", "APPROVED", "ARCHIVED"]


class CostCentreProfileUpsertRequest(BaseModel):
    cost_centre_id: uuid.UUID
    branch_id: uuid.UUID | None = None
    centre_type: CentreType = "DEPARTMENT"
    project_status: ProjectStatus = "ACTIVE"
    start_date: date | None = None
    end_date: date | None = None
    estimated_revenue: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    estimated_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    manager_name: str | None = Field(default=None, max_length=120)
    notes: str | None = None


class CostCentreProfileResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    cost_centre_id: uuid.UUID
    cost_centre_code: str
    cost_centre_name: str
    category_name: str
    branch_id: uuid.UUID | None
    centre_type: CentreType
    project_status: ProjectStatus
    start_date: date | None
    end_date: date | None
    estimated_revenue: str
    estimated_cost: str
    manager_name: str | None
    notes: str | None


class CostAllocationTargetInput(BaseModel):
    target_cost_centre_id: uuid.UUID
    target_ledger_id: uuid.UUID | None = None
    weight_or_percent: Decimal = Field(gt=Decimal("0"))


class CostAllocationRuleCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    source_cost_centre_id: uuid.UUID | None = None
    source_ledger_id: uuid.UUID | None = None
    allocation_basis: AllocationBasis = "PERCENTAGE"
    effective_from: date
    effective_to: date | None = None
    description: str | None = None
    targets: list[CostAllocationTargetInput] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_targets(self) -> "CostAllocationRuleCreateRequest":
        seen: set[uuid.UUID] = set()
        total = Decimal("0")
        for t in self.targets:
            if t.target_cost_centre_id in seen:
                raise ValueError("Duplicate target_cost_centre_id in allocation rule.")
            seen.add(t.target_cost_centre_id)
            total += t.weight_or_percent
        if self.allocation_basis == "PERCENTAGE" and abs(total - Decimal("100")) > Decimal("0.01"):
            raise ValueError("Percentage targets must sum to 100.00%.")
        return self


class CostAllocationTargetResponse(BaseModel):
    id: uuid.UUID
    target_cost_centre_id: uuid.UUID
    target_cost_centre_code: str
    target_cost_centre_name: str
    target_ledger_id: uuid.UUID | None
    weight_or_percent: str


class CostAllocationRuleResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    code: str
    name: str
    source_cost_centre_id: uuid.UUID | None
    source_ledger_id: uuid.UUID | None
    allocation_basis: AllocationBasis
    effective_from: date
    effective_to: date | None
    description: str | None
    is_active: bool
    targets: list[CostAllocationTargetResponse]


class CostAllocationExecuteRequest(BaseModel):
    rule_id: uuid.UUID
    financial_year_id: uuid.UUID | None = None
    period_from: date
    period_to: date
    posting_date: date
    source_ledger_id: uuid.UUID | None = None
    explicit_pool_amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    post_gl_reclassification: bool = True
    notes: str | None = None


class CostAllocationLineResponse(BaseModel):
    id: uuid.UUID
    target_cost_centre_id: uuid.UUID
    target_cost_centre_code: str
    target_cost_centre_name: str
    target_ledger_id: uuid.UUID
    share_percent: str
    allocated_amount: str


class CostAllocationBatchResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    rule_id: uuid.UUID
    rule_code: str
    batch_number: str
    period_from: date
    period_to: date
    posting_date: date
    source_ledger_id: uuid.UUID
    source_cost_centre_id: uuid.UUID | None
    total_pool_amount: str
    status: str
    voucher_id: uuid.UUID | None
    reversal_voucher_id: uuid.UUID | None
    notes: str | None
    posted_at: datetime
    lines: list[CostAllocationLineResponse]


class CostBudgetLineInput(BaseModel):
    ledger_id: uuid.UUID
    budget_type: BudgetType = "EXPENSE"
    period_month: int = Field(default=0, ge=0, le=12)
    budgeted_amount: Decimal = Field(ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=200)


class CostBudgetCreateRequest(BaseModel):
    financial_year_id: uuid.UUID | None = None
    cost_centre_id: uuid.UUID
    budget_code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    version: int = Field(default=1, ge=1)
    notes: str | None = None
    lines: list[CostBudgetLineInput] = Field(min_length=1)


class CostBudgetLineResponse(BaseModel):
    id: uuid.UUID
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    budget_type: BudgetType
    period_month: int
    budgeted_amount: str
    notes: str | None


class CostBudgetResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    cost_centre_id: uuid.UUID
    cost_centre_code: str
    cost_centre_name: str
    budget_code: str
    name: str
    version: int
    status: BudgetStatus
    total_budget_amount: str
    notes: str | None
    approved_at: datetime | None
    lines: list[CostBudgetLineResponse]


class ProjectProfitabilityRow(BaseModel):
    cost_centre_id: uuid.UUID
    cost_centre_code: str
    cost_centre_name: str
    category_name: str
    centre_type: str
    project_status: str
    estimated_revenue: str
    estimated_cost: str
    gl_revenue: str
    gl_direct_expense: str
    allocated_overhead: str
    total_cost: str
    net_profit: str
    margin_percent: str
    entry_count: int


class ProjectProfitabilityResponse(BaseModel):
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    from_date: date
    to_date: date
    currency_code: str
    rows: list[ProjectProfitabilityRow]
    total_revenue: str
    total_cost: str
    total_net_profit: str


class BudgetVarianceRow(BaseModel):
    budget_id: uuid.UUID
    budget_code: str
    cost_centre_id: uuid.UUID
    cost_centre_code: str
    cost_centre_name: str
    ledger_id: uuid.UUID
    ledger_code: str
    ledger_name: str
    budget_type: BudgetType
    period_month: int
    budgeted_amount: str
    actual_amount: str
    variance_amount: str
    utilization_percent: str
    over_budget: bool


class BudgetVarianceResponse(BaseModel):
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    currency_code: str
    rows: list[BudgetVarianceRow]
    total_budgeted: str
    total_actual: str
    total_variance: str


class CostAnalysisCategoryRow(BaseModel):
    category_id: uuid.UUID
    category_code: str
    category_name: str
    centre_count: int
    total_debit: str
    total_credit: str
    net_expense: str
    share_percent: str


class CostAnalysisResponse(BaseModel):
    company_id: uuid.UUID
    financial_year_id: uuid.UUID
    from_date: date
    to_date: date
    currency_code: str
    total_gl_expense: str
    allocated_gl_expense: str
    unallocated_gl_expense: str
    categories: list[CostAnalysisCategoryRow]
