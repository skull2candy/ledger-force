# LedgerForge ERP — Architecture Overview

## 1. Modular Monolith Design

LedgerForge ERP is structured as a modular monolith inside `apps/api/app/modules/` backed by a Next.js App Router frontend (`apps/web`) and shared contracts (`packages/shared`).

```text
apps/
  api/app/
    core/          # Config, SQLAlchemy engine, Redis, Argon2id/TOTP, RBAC, CSRF, Audit
    modules/
      health/      # Liveness & PostgreSQL/Redis readiness probes
      auth/        # Registration, login, HttpOnly sessions, MFA TOTP
      tenants/     # SaaS organizations & organization memberships
      companies/   # Accounting companies, context switching, financial years
      audit/       # Append-only tenant-scoped audit trail
    worker/        # Celery background tasks via Redis broker
  web/             # Next.js App Router enterprise shell
packages/
  shared/          # Shared TypeScript contracts, shortcuts, decimal/date helpers
infrastructure/    # Docker Compose, Dockerfiles, PostgreSQL backup/restore scripts
```

## 2. Multi-Tenant Isolation & Anti-IDOR Enforcement

1. **Organization boundary**: Every tenant-owned table (`organization_memberships`, `companies`, `company_memberships`, `financial_years`, `audit_logs`) stores `organization_id` (`UUID` FK to `organizations.id`) with composite indexes.
2. **Server-side session context**: The `lf_session` `HttpOnly` cookie maps to a SHA-256 hashed `user_sessions` record storing `active_organization_id`, `active_company_id`, and `active_financial_year_id`.
3. **Zero trust in client-supplied tenant IDs**: Route handlers resolve `TenantContext` via `get_tenant_context` / `require_permission`, verify active `OrganizationMembership` and `CompanyMembership`, and scope every query by `organization_id = ctx.organization.id`. Cross-tenant IDs return `404` or `403`.
4. **CSRF defense**: Mutating HTTP requests (`POST`, `PUT`, `PATCH`, `DELETE`) require `X-CSRF-Token` matching the session's `csrf_token` in constant time.

## 3. Financial Data & Statutory Invariants

- **Exact monetary types**: All monetary columns must use `NUMERIC(18, 4)` (`MoneyNumeric`) and Python `decimal.Decimal` — never binary `float`.
- **Timestamps vs. accounting dates**: System timestamps (`created_at`, `updated_at`, `closed_at`) use UTC `TIMESTAMPTZ`. Accounting periods (`books_beginning_from`, `financial_years.start_date`, `end_date`) use company-local calendar `DATE` values alongside each company's `timezone`.
- **Immutable history & period closing**: Closed financial years (`CLOSED`) cannot be reopened silently. Subsequent voucher/journal modules must enforce balanced double-entry transactions (`SUM(debit) == SUM(credit)`) and controlled reversal vouchers rather than silent edits or deletes.
- **Configurable statutory rules**: No tax rates or statutory rules are hardcoded. Future GST, TDS, and TCS engines will consume effective-dated, versioned rule tables owned per country/company configuration.
- **Migrations only**: Schema changes are applied exclusively via Alembic (`apps/api/alembic/versions/`).
