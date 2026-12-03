# LedgerForge ERP

Production-oriented, multi-tenant cloud accounting and ERP SaaS foundation built with **Next.js App Router (TypeScript + Tailwind CSS)**, **FastAPI (Python 3.12 + SQLAlchemy 2 + Alembic)**, **PostgreSQL 16**, **Redis 7**, and **Celery**.

## Repository Layout

- `apps/web` — Next.js App Router frontend with keyboard-first enterprise shell, dark/light theme, and typed API client
- `apps/api` — Modular monolith FastAPI backend, Alembic migrations, Celery worker, and pytest suite
- `packages/shared` — Shared TypeScript types, keyboard shortcut registry, and precision-safe decimal/date helpers
- `infrastructure` — Docker Compose dev/prod stacks, Caddy HTTPS proxy, production Dockerfiles, and backup/restore/rollback scripts
- `docs` — Architecture overview, Production Readiness Audit, Deployment Runbook, Statutory Assumptions, ADRs, and roadmap
- `tests` — Playwright end-to-end and WCAG 2.1 AA accessibility test suite

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` at the repository root and update secrets as needed.
2. Start all services and run Alembic migrations automatically:

```bash
docker compose -f infrastructure/docker-compose.yml up --build
```

3. Open:
   - Web UI: `http://localhost:3000`
   - FastAPI OpenAPI Docs: `http://localhost:8000/api/v1/docs`
   - Health Check: `http://localhost:8000/api/v1/health`

## Local Verification Commands

```bash
# Shared package build & unit tests
npm run test:shared

# Web lint, typecheck, unit tests, and production build
npm run lint:web
npm run typecheck:web
npm run test:web
npm run build:web

# Backend lint, typecheck, migrations, and pytest (requires Python 3.12+)
cd apps/api
ruff check .
mypy app
alembic upgrade head
pytest

# Playwright UI/UX & Accessibility checks
npm run test:e2e
```

## Documentation

- [Production Readiness Audit & Feature Matrix](docs/production-readiness-audit.md)
- [Production Deployment & Disaster Recovery Runbook](docs/production-deployment-runbook.md)
- [Statutory & Accounting Assumptions](docs/statutory-assumptions-payroll-costing-mfg.md)
- [Architecture Overview](docs/architecture.md)
