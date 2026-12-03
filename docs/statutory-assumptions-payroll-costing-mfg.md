# Statutory & Accounting Assumptions Requiring External Verification

LedgerForge ERP ships **zero hardcoded statutory tax rates, exemption limits, or compliance portal integrations** for Indian Payroll, TDS/TCS, Cost Accounting, or Manufacturing. Every rule must be entered, versioned, and verified by qualified tax/accounting professionals against official gazette notifications prior to live use.

## 1. Payroll & Indian Statutory Deductions

| Statutory Domain | System Design | External Verification Required |
|---|---|---|
| **Employees' Provident Fund (EPF / EPS / EDLI)** | Versioned `PayrollStatutoryRule` (`statutory_type = 'EPF'`) with user-configured `wage_ceiling`, `employee_rate_percent`, `employer_rate_percent`, and `effective_from`. | Verify current EPFO statutory wage ceiling (and opt-in above-ceiling policies), employer split between EPF vs EPS, admin/EDLI charges, and ECR electronic challan formatting against EPFO notifications before remittance. |
| **Employees' State Insurance (ESI)** | Versioned rule (`statutory_type = 'ESI'`) with `max_gross_threshold` eligibility check and employee/employer % rates. | Verify current ESIC gross wage ceiling, disabled-employee thresholds, contribution periods (Apr–Sep / Oct–Mar), and ESIC portal filing formats. |
| **State Professional Tax (PT)** | State-scoped versioned slab rule (`statutory_type = 'PT'`, `state_code`, progressive `slabs_json` or fixed amount). | State PT Acts vary by Indian State/UT (including gender, month-specific e.g. February adjustment slabs, and disabled/senior exemptions). Verify State Commercial Tax schedules directly. |
| **Labour Welfare Fund (LWF)** | Configurable versioned rule (`statutory_type = 'LWF'`, `state_code`). | Verify half-yearly/annual deduction cycles and employer/employee shares under applicable State LWF Boards. |
| **TDS on Salaries (Section 192)** | Configurable rule (`statutory_type = 'TDS_SALARY'`) + per-run `manual_tds_override`. | Users must configure/verify current Income Tax Act / Finance Act tax regimes (Old vs New), standard deduction, 80C/80D/HRA exemptions, marginal relief, surcharge, and 4% Health & Education Cess. **TRACES Form 24Q / FVU validation and Form 16 Part A/B digital signing are NOT complete without authorized TRACES/NSDL credentials and live integration tests.** |
| **Bonus, Gratuity & Leave Encashment** | Overridable per-period `bonus_amount` and Leave Quota tracking. | Verify Payment of Bonus Act eligibility ceilings, Payment of Gratuity Act (5-year continuous service / ceiling) actuarial provisions, and Shops & Establishments leave carry-forward laws. |

## 2. Cost Accounting & Budgets

- **Cost Allocation Policies**: Allocation rules (`PERCENTAGE` / `FIXED_WEIGHT`) distribute pool GL amounts across Cost Centres and post balanced GL `JOURNAL` reclassifications. Organizations subject to **Indian Cost Accounting Standards (CAS)** or statutory **Cost Audit (Form CRA-1 / CRA-3)** under Companies Act Sec 148 must validate allocation bases with a practicing Cost Accountant.
- **Departmental & Project Budgets**: Variance compares **APPROVED** budgets against posted `JournalEntry` balances; unposted drafts or non-GL commitments do not affect variance.

## 3. Manufacturing Execution & WIP Inventory Valuation

- **Valuation Basis**: Consumed raw materials inherit perpetual **FIFO** or **Weighted Average** layer costs from Inventory Management (`inventory.service`); recovered scrap credits WIP based on user-assessed recoverable value (`scrap_value`) per **Ind AS 2 / AS 2** (by-products/scrap measured at net realizable value deducted from cost of conversion).
- **Normal vs Abnormal Wastage**: Abnormal wastage (`wastage_cost`) is written off immediately from WIP to the configured Wastage Loss / Variance ledger rather than capitalized into Finished Goods unit cost. Organizations must review yield loss tolerances periodically.
