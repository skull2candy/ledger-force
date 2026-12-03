# ADR 0001: Modular Monolith, Session Auth, and Tenant Context Foundation

- **Status**: Accepted
- **Date**: 2026-12-02

## Context

LedgerForge ERP requires strict transactional guarantees for double-entry accounting, strong multi-tenant isolation across SaaS organizations and companies, and an architecture that can evolve into full Indian statutory compliance (GST, TDS, TCS), inventory, banking, payroll, and reporting without premature microservices overhead.

## Decisions

1. **Modular Monolith over Microservices**: All accounting domains share a single PostgreSQL database and FastAPI application with explicit module boundaries (`app/modules/*`) so ledger postings, stock movements, and audit logs commit within a single ACID transaction.
2. **Synchronous SQLAlchemy 2 + `psycopg` v3**: Ensures unified engine/session behavior across FastAPI, Alembic migrations, Celery workers, and pytest suites without async/sync driver divergence.
3. **Opaque HttpOnly Session Cookies + Server-Side Context**: Instead of stateless JWTs that cannot be immediately revoked or safely carry mutable active-company state, sessions are stored in `user_sessions` (hashed token) with active `organization_id`, `company_id`, and `financial_year_id`, paired with `X-CSRF-Token` verification on mutations.
4. **Argon2id + TOTP Readiness**: Passwords use Argon2id via `argon2-cffi`; TOTP MFA enrollment and verification (`pyotp`) are built into the foundation.
5. **Exact Decimal & Company-Local Dates**: Financial amounts use `NUMERIC(18, 4)`; system audit fields use UTC `TIMESTAMPTZ`; accounting boundaries use company-local `DATE` plus an explicit IANA `timezone`.

## Consequences

- Cross-module domain calls remain strongly typed and transactional.
- Every future tenant-owned table must include `organization_id` (and `company_id` where company-scoped) and obtain context exclusively from `TenantContext`.
