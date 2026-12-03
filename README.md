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

## Deploy on Vercel

LedgerForge runs as two [Vercel Services](https://vercel.com/docs/services) in one project. Next.js serves the pages and FastAPI handles `/api/v1` on the same domain, including sign-in cookies. The root configuration also builds the shared TypeScript package. The accounting API runs without a Celery worker because the existing worker only provides a health probe.

1. Push the repository and import it into Vercel. Choose **Services** as the Framework Preset and keep the Root Directory at the repository root. Use Node.js 24.x for the frontend. The API pins Python 3.12.
2. Connect a [PostgreSQL](https://vercel.com/docs/postgres) and a [Redis](https://vercel.com/docs/redis) database through Vercel Marketplace. Use a separate database for preview deployments when testing migrations.
3. Set these values in **Project Settings → Environment Variables** for the environment you deploy.

   | Variable | Value |
   | --- | --- |
   | `DATABASE_URL` | PostgreSQL connection string with TLS. An injected `POSTGRES_URL` also works. |
   | `REDIS_URL` | The native Redis connection string, typically `rediss://…`. An injected `KV_URL` also works. |
   | `ENVIRONMENT` | `production` |
   | `SECRET_KEY` | A stable random secret of at least 32 characters |
   | `SESSION_COOKIE_SECURE` | `true` |
   | `ALLOWED_ORIGINS` | Your application's HTTPS origin |
   | `DB_POOL_SIZE` and `DB_MAX_OVERFLOW` | Start with `2` and `0` per function instance |
   | `NEXT_PUBLIC_API_BASE_URL` | `/api/v1`. This is also the default when Vercel's system environment variables are enabled. |

4. Initialize the target PostgreSQL schema before testing the deployment. Set `DATABASE_URL` in your local shell to the database's **direct** connection string, then run from the repository root.

   ```bash
   cd apps/api
   python -m pip install .
   python -m alembic upgrade head
   ```

5. Deploy, then open `/api/v1/health/ready` on the Vercel domain. A healthy response confirms PostgreSQL and Redis are reachable. Register a test company and post a voucher before importing live books. Open **Overview → Prepare accounts** to check the statements.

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
