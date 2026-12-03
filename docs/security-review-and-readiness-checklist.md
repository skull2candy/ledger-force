# LedgerForge ERP — SaaS Security Architecture Review & Readiness Checklist

**Status Note**: Do not interpret implemented security controls as third-party compliance certification (SOC 2, ISO 27001, GDPR, or Indian statutory portal approval). All controls below must pass live CI against PostgreSQL 16 + Redis 7 and independent security review prior to production launch.

---

## 1. Multi-Tenant SaaS Security Architecture Controls

| Control Area | Implementation | Enforcement Mechanism & Evidence Files |
|---|---|---|
| **Role-Based Access Control (RBAC)** | Granular permissions (`org:governance`, `fy:reopen`, `voucher:approve`) added to org & company role matrices. | [rbac.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/core/rbac.py) |
| **PostgreSQL Row-Level Security (RLS)** | Transaction-local tenant GUC (`app.current_organization_id`) bound in `get_tenant_context`; `ENABLE` + `FORCE ROW LEVEL SECURITY` policies on 8 tenant-scoped core tables (`companies`, `financial_years`, `vouchers`, `voucher_lines`, `journal_entries`, `audit_logs`, `organization_settings`, `organization_invitations`). | [context.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/core/context.py), [20261203_0010_saas_security_hardening.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/alembic/versions/20261203_0010_saas_security_hardening.py) |
| **Secure Onboarding & Invitations** | Single-use expiring `OrganizationInvitation` records storing HMAC/peppered SHA-256 `token_hash` (never plaintext at rest); privilege escalation blocked when non-owners attempt `org_owner` invite; existing users must authenticate password + TOTP (or active matching session) to accept. | [models.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/tenants/models.py), [service.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/tenants/service.py), [service.py (auth)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/auth/service.py) |
| **Brute-Force Lockout & Activity History** | Tracks `failed_login_attempts`, `locked_until`, `last_login_at`, `last_login_ip` on `users`. Five consecutive invalid password/MFA attempts lock authentication for 15 minutes (`429 ACCOUNT_TEMPORARILY_LOCKED`). User-facing `GET /auth/activity` surfaces tenant-scoped security events. | [models.py (auth)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/auth/models.py), [router.py (auth)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/auth/router.py) |
| **Admin MFA Governance** | `OrganizationSettings.require_mfa_for_admins` cannot be activated unless the enabling administrator already has TOTP MFA enabled (`409 MFA_REQUIRED_FOR_POLICY`). Un-enrolled `org_owner`, `org_admin`, or `company_admin` accounts receive `403 MFA_ENROLLMENT_REQUIRED` on tenant endpoints while keeping `/auth/mfa/totp/*` accessible for self-enrollment. | [context.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/core/context.py), [service.py (tenants)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/tenants/service.py) |
| **Maker-Checker Voucher Control** | When `require_maker_checker_vouchers` is enabled and `total_debit >= maker_checker_threshold`, creators cannot self-approve (`403 MAKER_CHECKER_VIOLATION`) and unapproved vouchers cannot post (`409 APPROVAL_REQUIRED`). Dedicated `GET /companies/{company_id}/vouchers/{voucher_id}/audit-trail`. | [service.py (ledger)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/ledger/service.py), [router.py (ledger)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/ledger/router.py) |
| **Controlled FY Reopen** | Reopening `LOCKED`/`CLOSED` periods requires `fy:reopen` permission and an audited justification `reason` (`POST .../financial-years/{fy_id}/reopen`), emitting `financial_year.reopened`. | [service.py (companies)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/companies/service.py), [router.py (companies)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/companies/router.py) |
| **Tamper-Evident Audit Chain & DB Trigger** | `AuditLog` stores per-org monotonic `sequence_no`, `prev_event_hash`, and deterministic canonical SHA-256 `event_hash`; `GET /audit-logs/verify-integrity` verifies sequence continuity and payload digests; PostgreSQL trigger `trg_audit_logs_immutable` blocks `UPDATE` and `DELETE` on `audit_logs`. | [audit.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/core/audit.py), [router.py (audit)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/audit/router.py) |
| **Quotas, Export, Retention & Offboarding** | `max_companies` & `max_users` quotas enforced on company creation & invitations; member removal revokes tenant sessions, preserves last `org_owner` (`409 LAST_ORG_OWNER_REQUIRED`), and supports orphaned PII redaction (`anonymize_user=true`). Governance bundle export (`GET /organizations/current/export`) & retention hygiene (`POST /organizations/current/retention/cleanup`) purge expired sessions/invites while preserving immutable GL and audit history. | [router.py (tenants)](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/app/modules/tenants/router.py), [organizations/page.tsx](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/web/src/app/(workspace)/organizations/page.tsx) |

---

## 2. Dependency Vulnerability Scan (`npm audit --json`)

Executed against workspace Node dependencies (`416` total packages: `28` prod, `352` dev, `87` optional):

- **Total Vulnerabilities**: `2` (`0` Critical, `1` High, `1` Moderate, `0` Low).
- **Details**:
  - `next` (`9.3.4-canary.0 - 16.3.0-preview.10`, currently `15.5.29`): **Moderate** (pulls vulnerable bundled `postcss` <= `8.5.22`, which has High CWE-22/CWE-200 advisories `GHSA-6g55-p6wh-862q`, `GHSA-r28c-9q8g-f849` and Moderate advisories `GHSA-qx2v-qp2m-jg93`, `GHSA-fxqj-rqcc-2cmp` for build-time CSS source-map / stringify edge cases).
  - **Fix Status**: `npm audit` reports remediation requires a breaking SemVer major upgrade (`next@16.5.0`). Not auto-upgraded during this hardening pass to avoid unverified Next 16 breaking changes; scheduled for dedicated framework upgrade evaluation.
- **Python Dependencies (`pip-audit` / `safety`)**: **PENDING CI** — Python 3.12 and Docker are not installed on this Windows host.

---

## 3. Production-Readiness Security Checklist

### Passed Locally (Observed Output on Current Windows Host)
- [x] Shared TypeScript build & unit tests (`npm run test:shared`): **6/6 passed**
- [x] Web TypeScript strict check (`npm run typecheck:web`): **0 errors**
- [x] Web ESLint check (`npm run lint:web`): **0 errors, 0 warnings**
- [x] Web unit tests (`npm run test:web`): **2/2 passed**
- [x] Next.js standalone production build (`npm run build:web`): **43/43 routes built cleanly**
- [x] Playwright UI/UX & axe-core WCAG 2.1 AA suite (`npx playwright test -c tests/playwright.config.ts tests/e2e/ui-ux-accessibility.spec.ts`): **3/3 passed** (*route-mocked `/api/v1/**` harness; backend API not launched on this host*)
- [x] Node dependency audit (`npm audit --json`): **Completed** (0 critical, 1 high, 1 moderate — documented above)

### Pending Execution in Linux/Docker CI Before Staging/Production Sign-Off
- [ ] Backend test suite (`pytest` including [test_saas_security_hardening.py](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/apps/api/tests/test_saas_security_hardening.py)) — **NOT RUN LOCALLY** (Python absent on host)
- [ ] Backend static checks (`ruff check`, `mypy app`) — **NOT RUN LOCALLY**
- [ ] Alembic migration `20261203_0010` `upgrade head` & `downgrade -1` against live **PostgreSQL 16** — **NOT RUN LOCALLY** (PostgreSQL/Docker absent on host)
- [ ] Live verification of PostgreSQL RLS (`SET LOCAL app.current_organization_id`) and `trg_audit_logs_immutable` trigger under an unprivileged non-superuser PostgreSQL application role (DB superusers bypass `FORCE ROW LEVEL SECURITY` unless `NOBYPASSRLS` role is verified) — **CRITICAL CI/STAGING CHECK**
- [ ] Python vulnerability scan (`pip-audit`) and container image Trivy/Grype scan — **PENDING CI**
- [ ] Dedicated `ENCRYPTION_KEY` / `MultiFernet` keyring decoupling from session `SECRET_KEY` and WAF/Caddy rate-limiter fail-closed backup rules (remaining backlog items from prior architecture review) — **OPEN RISK**
