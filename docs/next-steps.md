# LedgerForge ERP — Next-Step Implementation Checklist

This checklist tracks the phased roadmap beyond the completed foundation.

## Phase 1: Foundation (Completed)
- [x] Monorepo structure (`apps/web`, `apps/api`, `packages/shared`, `infrastructure`, `docs`, `tests`)
- [x] Local Docker Compose (`postgres`, `redis`, `migrate`, `api`, `worker`, `web`) + backup/restore scripts
- [x] FastAPI health checks (`/api/v1/health`, `/live`, `/ready`)
- [x] Alembic initial schema migration (`20261202_0001`)
- [x] Argon2id auth, HttpOnly sessions, CSRF protection, TOTP MFA setup/verify, RBAC matrix
- [x] Organizations, memberships, companies, company switching, financial years (overlap & close controls), audit logs
- [x] Next.js App Router enterprise shell (dark/light mode, `Ctrl+K` command palette, `Alt+C` company switcher, `Alt+/` shortcuts)

## Phase 2: Core Double-Entry Accounting & Masters
- [x] Account Groups hierarchy (Assets, Liabilities, Income, Expenses, Equity, Primary & Subgroups)
- [x] Chart of Accounts / Ledgers (unique codes, Cash/Bank/Debtor/Creditor/Tax/Expense types, opening balances in `NUMERIC(18, 4)` with Dr/Cr direction, FY opening-balance migration, controlled edits, CSV import/export)
- [x] Cost Centres & Cost Categories
- [x] Voucher Types & Numbering Series (Journal, Contra, Payment, Receipt, Sales, Purchase, Credit/Debit Note; per-FY transaction-safe numbering)
- [x] Atomic Double-Entry Journal & Voucher Posting service (`SUM(debit) == SUM(credit)`, `Idempotency-Key`, period status `OPEN` enforcement)
- [x] Controlled Voucher Reversal & Amendment workflow (immutable posted vouchers + mirror reversal entries + audit logs)
- [x] Trial Balance report (`GET /companies/{id}/reports/trial-balance`, live Dr/Cr tie-out)
- [x] Full Financial Reporting Suite (Balance Sheet, Profit & Loss, Day Book, General Ledger, Cash Book, Bank Book, Journal Register, Group Summary, Receivables/Payables & FIFO Ageing, Direct/Indirect Cash Flow, Fund Flow, Cost Centre Report, Comparative Periods, Configurable Account Mappings, Branches, Print, Excel `.xlsx`, PDF)
- [x] Printable GST Tax Invoice template (`window.print()` / `@media print`) & voucher cross-linking (PDF voucher receipts remain open)

## Phase 3: Configurable Statutory & Indian Tax Engine
- [x] Effective-dated, versioned Tax Rule Registry (no hardcoded rates; requires statutory verification against official CBIC sources)
- [x] GST configuration, Sales/Purchase, Credit/Debit Notes, RCM & ITC tracking, GSTR-1/3B preparation, GSTR-2B reconciliation, and E-Invoice / E-Way Bill gateway interfaces (`CREDENTIALS_REQUIRED` until authorized IRP/GSP credentials are integrated and live-tested)
- [x] TDS & TCS statutory accounting (versioned effective-dated section rules with verification checkpoints, deductor/deductee PAN/TAN validation, cumulative/threshold evaluation, Sec 197 certificates, challan payments, GL voucher posting & reconciliation, and Form 26Q/27Q/27EQ/16A/27D working prep — TRACES/TIN-NSDL/FVU filing remains unverified pending official credentials)

## Phase 4: Inventory, Banking, Cost Centres & Enterprise Modules
- [x] Inventory Management & Manufacturing (Stock groups, categories, SKUs, UOMs & conversions, Godowns, Opening stock, Receipts, Issues, Transfers, Batch/Expiry/Serial tracking, Physical verification, Reorder levels, FIFO & Weighted Avg valuation, Ageing, BOMs, Manufacturing journals, Perpetual GL reconciliation, Sales/Purchase integration)
- [x] Manufacturing Execution & Job Costing (Production Orders, Material Issues to WIP, Direct Labour & Overhead absorption, Finished Goods / Scrap / Wastage completion, WIP Variance Closure & GL Reconciliation)
- [x] Cost Accounting & Budgets (Cost centre project/department profiles, Overhead allocation rules & GL runs, Departmental/Project Budgets & Approval, Project Profitability, Budget Variance & Cost Analysis)
- [x] Bank Accounts (encrypted account numbers + audit trail), Cheque Book Tracking, Cash & Bank Vouchers, Configurable CSV/TSV/XLSX Statement Import, Duplicate Detection, Suggested/Manual/Partial/Many-to-One Matching, Explicit Authorized Posting, BRS & Cash Flow Analysis
- [x] Payroll & Configurable Statutory Deductions (Departments, Employee Masters with PAN/encrypted Bank Details, Attendance & Leave LOP proration, Pay Components, Salary Structures, Versioned EPF/ESI/PT/TDS rules with verification checkpoints, Payroll Runs, Printable Payslips, GL Expense/Liability Postings, Payment Vouchers & GL Reconciliation)
- [ ] Multi-currency exchange rates & realized/unrealized forex gain/loss
