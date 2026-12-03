# LedgerForge ERP — Production Deployment, Security & Disaster Recovery Runbook

> **Important**: Never deploy directly to live production or execute schema/data operations against live customer financial databases without change approval, pre-flight backup verification, and secret injection from a managed Secrets Manager.

---

## 1. Architecture & Container Topology

- **Ingress (`caddy`)**: Caddy 2 ([Caddyfile](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/infrastructure/caddy/Caddyfile)) terminates TLS 1.2/1.3 (auto-ACME / Let's Encrypt), redirects HTTP `:80` → HTTPS `:443`, enforces HSTS (`max-age=63072000; includeSubDomains; preload`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and routes `/api/*` → `api:8000` and `/*` → `web:3000`.
- **Application API (`api`)**: [Dockerfile.api](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/infrastructure/Dockerfile.api) runs FastAPI/Uvicorn (`--workers ${UVICORN_WORKERS:-4} --proxy-headers`) as non-root `ledgerforge` user with `/api/v1/health/live` container healthcheck.
- **Background Worker (`worker`)**: Celery worker backed by Redis for asynchronous tasks/exports.
- **Frontend Web (`web`)**: [Dockerfile.web](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/infrastructure/Dockerfile.web) multi-stage Alpine standalone Node 24 server running as non-root `nextjs` user.
- **Managed Data Plane**:
  - **Managed PostgreSQL 16+**: Multi-AZ RDS / Cloud SQL / Flexible Server with `sslmode=require`, Automated PITR (Point-in-Time Recovery), encrypted EBS/disk KMS volumes, and least-privilege app role (`ledgerforge_app`).
  - **Managed Redis 7+**: TLS enabled (`rediss://...`), password/ACL auth, AOF persistence (`appendonly yes`).

---

## 2. Secrets Management & Environment Configuration

Start from [.env.production.example](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/.env.production.example). Store sensitive values in **AWS Secrets Manager**, **GCP Secret Manager**, or **HashiCorp Vault**—never commit `.env.production` or bake secrets into Docker images:

| Variable | Requirement in Production |
|---|---|
| `ENVIRONMENT` | Must be `production` (enables strict startup guards in `app/core/config.py`). |
| `SECRET_KEY` | ≥ 48-char CSPRNG secret (`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`). Used for session HMAC & Fernet at-rest bank encryption (`banking/crypto.py`). |
| `DATABASE_URL` | `postgresql+psycopg://<user>:<pass>@<managed-pg-host>:5432/ledgerforge?sslmode=require`. Application fails fast if dev password or SQLite is supplied. |
| `REDIS_URL` / `CELERY_*` | `rediss://:<acl-password>@<managed-redis-host>:6379/0` |
| `SESSION_COOKIE_SECURE` | `true` (enforced by `Settings.validate_production_security()`). |
| `ALLOWED_ORIGINS` | Explicit HTTPS origin (`https://erp.example.com`); wildcard `*` is rejected on startup. |

---

## 3. Build, Migration & Controlled Deployment Sequence

1. **Build & Verify Images**:
   ```sh
   docker compose -f infrastructure/docker-compose.prod.yml build
   ```
2. **Pre-Migration Backup**:
   ```sh
   BACKUP_ENCRYPTION_KEY="$BACKUP_KEY" sh infrastructure/scripts/backup-postgres.sh
   ```
3. **Run Database Migrations (`migrate` one-shot service)**:
   ```sh
   docker compose -f infrastructure/docker-compose.prod.yml run --rm migrate
   ```
4. **Bring Up Application Tier**:
   ```sh
   docker compose -f infrastructure/docker-compose.prod.yml up -d api worker web caddy
   ```
5. **Post-Deploy Verification**:
   - `curl -fsS https://$ERP_DOMAIN/api/v1/health/live` → `{"status":"alive",...}`
   - `curl -fsS https://$ERP_DOMAIN/api/v1/health/ready` → `200 OK` with `"postgres":{"status":"ok"}` and `"redis":{"status":"ok"}`
   - `curl -fsS https://$ERP_DOMAIN/api/v1/health/metrics` → non-sensitive uptime & version check.

---

## 4. Monitoring, Structured Logging & Alerting

- **Logs**: API emits single-line structured JSON (`LOG_FORMAT=json`) with `timestamp`, `level`, `request_id`, `method`, `path`, `status_code`, `duration_ms`. Ship container stdout to CloudWatch Logs / Grafana Loki / Datadog.
- **Recommended Alerts**:
  1. `GET /api/v1/health/ready` returning `503` for > 2 consecutive checks.
  2. HTTP `5xx` rate > 1% or p95 API latency > 1000ms.
  3. PostgreSQL connection pool exhaustion / lock waits (`pg_stat_activity`).
  4. Backup job non-zero exit or missing `.sha256` manifest in daily snapshot schedule.

---

## 5. Migration Rollback Procedure

If an application release introduces a schema defect:

1. **Stop mutating traffic / scale down `api` and `worker`**:
   ```sh
   docker compose -f infrastructure/docker-compose.prod.yml stop api worker
   ```
2. **Run safe Alembic rollback with pre-rollback snapshot**:
   ```sh
   docker compose -f infrastructure/docker-compose.prod.yml run --rm \
     -e BACKUP_ENCRYPTION_KEY="$BACKUP_KEY" \
     migrate sh -c "alembic downgrade -1"
   ```
   *(Or invoke [rollback-migration.sh](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/infrastructure/scripts/rollback-migration.sh) directly against your database host.)*
3. **Redeploy previous known-good container tag** (`vX.Y.Z`) and verify `/api/v1/health/ready`.

---

## 6. Backups & Disaster Recovery (DR)

- **Target Objectives (Recommended Baseline)**:
  - **RPO**: ≤ 5 minutes via Managed PostgreSQL continuous WAL archiving (PITR) + daily encrypted logical `pg_dump` snapshots ([backup-postgres.sh](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/infrastructure/scripts/backup-postgres.sh)).
  - **RTO**: ≤ 30 minutes to restore into a fresh Managed PostgreSQL instance + redeploy immutable containers.
- **Restore & Integrity Verification**:
  - [backup-postgres.sh](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/infrastructure/scripts/backup-postgres.sh) produces gzipped (optionally AES-256-PBKDF2 encrypted `.sql.gz.enc`) snapshots with `.sha256` checksum manifests and configurable retention pruning (`BACKUP_RETENTION_DAYS=30`).
  - [restore-postgres.sh](file:///c:/Users/skull2candy/Documents/Antigravity/ACCOUNTING/infrastructure/scripts/restore-postgres.sh) validates the SHA-256 manifest before restoring inside `--single-transaction --set ON_ERROR_STOP=1`.
  - Schedule a **monthly restore drill** into an isolated staging DB and run trial-balance reconciliation checks on restored data.
