# LedgerForge ERP — Production Readiness Audit, Completion Matrix & Risk Register

---

## 1. Feature-Completion Matrix (Module Inventory)

Status classification strictly reflects code present in the repository and tests available for each domain:

| Module / Capability | Status | Implemented Scope | Remaining Gaps / Caveats |
|---|---|---|---|
| **SaaS Multi-Tenancy, Auth, MFA & RBAC** | **Complete** | Org/Company scoping, `Argon2id` password hashing, `HttpOnly` sessions, constant-time CSRF (`X-CSRF-Token`), TOTP MFA, role/permission matrix (`ORG_OWNER`..`VIEWER`), rate limiting. | SSO / SAML / OAuth2 enterprise IdP not implemented; Redis rate limiter fails open during Redis outage (`rate_limit.py`). |
| **Companies, Branches & Financial Years** | **Complete** | Multi-company per org, branches, FY open/lock/close workflows, company-local dates + UTC timestamps. | Period close hard-lock checks exist, but automated year-end P&L closing entry wizard is manual via Opening Balance Migration. |
| **Accounting Masters** | **Complete** | Standard/custom Account Groups, Ledgers (Cash/Bank/Debtor/Creditor/Tax/Expense), unique codes, FY Opening Balances & Migration, Cost Categories/Centres, CSV import/export, server-side pagination & search. | Bulk XLSX master import uses CSV parser UI. |
| **Double-Entry GL Engine & Vouchers** | **Complete** | 8 voucher types (`JOURNAL`, `CONTRA`, `PAYMENT`, `RECEIPT`, `SALES`, `PURCHASE`, `DEBIT_NOTE`, `CREDIT_NOTE`), Draft→Post→Reverse lifecycle, Decimal arithmetic, idempotency keys, row-locked sequential numbering. | Multi-step maker-checker approval queue is single-stage `APPROVED` state without configurable monetary threshold routing. |
| **Financial Reporting Suite** | **Complete** | Trial Balance, Balance Sheet, P&L, Day Book, General Ledger, Cash/Bank Book, Journal Register, Group Summary, Receivables/Payables & FIFO Ageing, Direct/Indirect Cash Flow, Fund Flow, Cost Centre Report, Comparative periods, Print, Excel `.xlsx` & PDF exports. | Custom user-defined Schedule III note formulas beyond mapped account groups remain basic. |
| **Indian GST & Taxation** | **Partial (Core Complete; Gov Portals Stubbed)** | Customer/Supplier masters, PAN/GSTIN checksum, HSN/SAC, effective-dated tax rules, CGST/SGST/IGST/Cess, RCM, ITC, Sales/Purchase/Notes, GSTR-1/3B summaries, GSTR-2B recon, printable GST invoice. | **Live IRP E-Invoicing & E-Way Bill GSP integrations return `CREDENTIALS_REQUIRED`** until licensed NIC/GSP API credentials & live sandbox/prod testing are supplied. |
| **Inventory Management** | **Complete** | Stock Groups/Categories/Items/SKUs, UOM conversions, Godowns, Opening Stock, Receipts/Issues/Transfers/Adjustments/Physical Verification, Batch/Expiry/Serial tracking, Reorder alerts, FIFO & Weighted Average valuation, Inventory Ageing & Perpetual GL tie-out. | Barcoding / scanner hardware integration not included. |
| **Banking & Reconciliation** | **Complete** | Fernet-encrypted & masked Bank Accounts, Cheque books/leaves, Cash/Bank vouchers, CSV/TSV/XLSX statement import, duplicate detection, suggested/manual/partial/many-to-one matching, explicit authorized voucher posting, BRS & Liquidity Cash Flow. | Direct Open Banking / Host-to-Host bank SFTP / Account Aggregator API feeds not implemented (file import only). |
| **TDS & TCS Accounting** | **Partial (Core Complete; TRACES Unverified)** | Deductor TAN/PAN validation, Deductee masters, versioned section rules with `verification_status`, cumulative/single thresholds, Sec 197 certificates, missing PAN higher rates, Challan BSR/CIN payment & allocation lock, 26Q/27Q/27EQ working prep & GL recon. | **Tax rates/thresholds require external CA/CBDT verification.** Official **TRACES / TIN-NSDL FVU validation and Form 16A/27D digital signature generation** are not integrated. |
| **Cost Accounting & Budgets** | **Complete** | Cost Centre department/project/job profiles, overhead allocation rules + GL reclassification batches & reversals, Draft/Approve departmental budgets, Project Profitability, Budget Variance & Cost Analysis reports. | Commitment accounting (PO encumbrances before invoice/GL) not tracked in variance. |
| **Manufacturing Execution & WIP** | **Complete** | BOMs, Production Orders, Material Issues to WIP (`StockMovement` + GL), Direct Labour & Overhead absorption, Finished Goods + Scrap + Wastage completion, WIP variance closure & live GL WIP tie-out. | Multi-level Shop-Floor Routing / Gantt machine capacity scheduling not included. |
| **Payroll & Statutory Deductions** | **Partial (Core Complete; Statutory Portals Unverified)** | Departments, Employees (PAN/IFSC/encrypted Bank), Pay Components, Salary Structures, Leave/Attendance LOP proration, versioned EPF/ESI/PT/LWF/TDS rules, Payroll Runs, Printable Payslips, Cost-Centre GL postings, Liability Payment Vouchers & GL recon. | **Statutory rates/slabs must be verified against EPFO/ESIC/State PT/Finance Act notifications.** **EPFO ECR upload, ESIC monthly filing, and TRACES Form 24Q / Form 16** APIs are not implemented. |
| **Multi-Currency Forex Gain/Loss** | **Partial** | `currency_code` + `exchange_rate` stored on vouchers and base currency conversion (`base_debit_amount` / `base_credit_amount`). | **Automated realized forex gain/loss on bill settlement & period-end unrealized FX revaluation engine are Missing.** |
| **Enterprise UI/UX, A11y & CI/CD** | **Complete (UI/CI Ready; Live Docker Pending)** | Light/Dark WCAG 2.1 AA contrast tokens, focus-trapped accessible dialogs, Breadcrumbs, Notifications, Command Palette, Configurable Keyboard Shortcuts, Docker prod files, Caddy HTTPS, Backup/Rollback scripts, GitHub Actions CI/CD. | Python/Docker not present on current Windows build host (see Test Scope below). |

---

## 2. Verification & Test Evidence Summary

### Executed Locally (Windows Host — Node.js v24.19.0 + Google Chrome)
- `npm run test:shared`: **6/6 passed** (`formatDecimalDisplay`, `suggestIndianFinancialYear`, `validatePan`/`validateGstin`, `validateTan`, `normalizeShortcutCombo`).
- `npm run typecheck:web` (`tsc --noEmit`): **0 errors**.
- `npm run lint:web` (`eslint .`): **0 errors, 0 warnings**.
- `npm run test:web`: **2/2 passed**.
- `npm run build:web` (`next build`): **43 routes compiled cleanly**.
- `npx playwright test -c tests/playwright.config.ts tests/e2e/ui-ux-accessibility.spec.ts`: **3/3 passed** (axe-core WCAG 2.1 AA in Light & Dark modes, collapsible sidebar persistence, breadcrumbs, Command Palette, configurable shortcuts, notification drawer, keyboard-first voucher entry). *Uses Playwright route interception for `/api/v1/**` because the FastAPI backend could not be launched on this host.*

### Not Executed Locally (Requires Python 3.12 + Docker / PostgreSQL + Redis Environment)
- Backend `pytest` suite (`12` test files including [test_payroll_costing_mfg.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/tests/test_payroll_costing_mfg.py) and [test_system_integration_and_concurrency.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/tests/test_system_integration_and_concurrency.py)) — **must be run in CI / Docker before any staging release**.
- `ruff check`, `mypy app`, `alembic upgrade head` & `alembic downgrade -1` reversibility test — configured in [.github/workflows/ci.yml](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/.github/workflows/ci.yml).
- Live full-stack E2E specs ([foundation.spec.ts](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/tests/e2e/foundation.spec.ts), [masters.spec.ts](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/tests/e2e/masters.spec.ts), [general-ledger.spec.ts](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/tests/e2e/general-ledger.spec.ts)).

---

## 3. Remaining Security, Compliance & Performance Risks

| Risk Category | Risk Description | Impact | Recommended Mitigation |
|---|---|---|---|
| **Security — Key Rotation** | `banking/crypto.py` derives Fernet key directly from `SECRET_KEY`. Rotating session `SECRET_KEY` without key versioning would invalidate encrypted bank account fields. | High | Introduce dedicated versioned `ENCRYPTION_KEY` / `MultiFernet` keyring rotation before production launch. |
| **Security — Rate Limiter Fail-Open** | `apps/api/app/core/rate_limit.py` fails open on `RedisError` so outages don't lock out users, exposing `/auth/login` to brute force during a Redis failure. | Medium | Keep Redis HA/Sentinel + add WAF / reverse-proxy IP rate limiting in Caddy or Cloud WAF. |
| **Compliance — Statutory Rates & Portals** | GST rates, TDS/TCS thresholds, EPF/ESI/PT slabs, and Sec 192 rules depend on user-configured entries; IRP, TRACES, and EPFO portals are not live-integrated. | High | Require Chartered Accountant sign-off on configured tax rules (`USER_VERIFIED`) and integrate official sandbox/prod GSP/TRACES credentials before statutory filing claims. |
| **Compliance — Audit Immutability** | `audit_logs` is append-only at application layer, not enforced via PostgreSQL `REVOKE UPDATE, DELETE` trigger/role policy. | Medium | Restrict `ledgerforge_app` DB role privileges and ship audit stream to immutable WORM/S3 archive. |
| **Performance — In-Memory Report Aggregations** | Several summary/payroll/ageing endpoints load FY rows for cross-dialect SQLite/Postgres parity instead of materialized views or Redis caching. | Medium | Benchmark at ≥100k journal entries/company; move heavy Ageing/Costing aggregations to PostgreSQL CTEs / indexed materialized snapshots. |

---

## 4. Next Engineering Priorities

1. **Execute Full CI Gate in Docker/GitHub Actions**: Run `ruff`, `mypy`, `alembic upgrade/downgrade`, all 12 `pytest` suites against PostgreSQL 16 + Redis 7, and full-stack Playwright E2E specs.
2. **Dedicated MultiFernet Keyring & Audit WORM Policy**: Decouple `ENCRYPTION_KEY` from `SECRET_KEY` and add PostgreSQL table-level immutability permissions on `journal_entries`, `stock_movements`, and `audit_logs`.
3. **Multi-Currency Forex Gain/Loss & Period Revaluation**: Implement realized FX difference calculation during receipt/payment allocation and unrealized month-end revaluation vouchers.
4. **Authorized Statutory Gateway Integrations**: Integrate licensed GST IRP/E-Way Bill GSP, GSTR-2B API sync, TRACES FVU/26Q/24Q validators, and EPFO ECR file generators with sandbox certification.
5. **Load Testing & Database Tuning**: Run `k6` / `locust` concurrency benchmarks on simultaneous voucher posting, stock FIFO layer locking, and large-dataset financial statements.
