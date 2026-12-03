"""FastAPI application factory for LedgerForge ERP."""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.banking.router import router as banking_router
from app.modules.companies.router import router as companies_router
from app.modules.costing.router import router as costing_router
from app.modules.gst.router import router as gst_router
from app.modules.health.router import router as health_router
from app.modules.inventory.router import router as inventory_router
from app.modules.ledger.router import router as ledger_router
from app.modules.manufacturing.router import router as manufacturing_router
from app.modules.masters.router import router as masters_router
from app.modules.payroll.router import router as payroll_router
from app.modules.reports.router import router as reports_router
from app.modules.tds.router import router as tds_router
from app.modules.tenants.router import router as tenants_router


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the modular monolith FastAPI application."""
    settings = settings_override or get_settings()
    configure_logging(level=settings.log_level, fmt=settings.log_format)
    req_logger = logging.getLogger("ledgerforge.http")

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url=f"{settings.api_v1_prefix}/docs" if settings.environment != "production" else None,
        redoc_url=f"{settings.api_v1_prefix}/redoc" if settings.environment != "production" else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID", "Idempotency-Key"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def attach_request_id_and_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        t0 = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if settings.environment in ("production", "staging") or settings.enable_hsts:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        req_logger.info(
            "http_request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    register_exception_handlers(app)

    api_prefix = settings.api_v1_prefix
    app.include_router(health_router, prefix=api_prefix)
    app.include_router(auth_router, prefix=api_prefix)
    app.include_router(tenants_router, prefix=api_prefix)
    app.include_router(companies_router, prefix=api_prefix)
    app.include_router(masters_router, prefix=api_prefix)
    app.include_router(ledger_router, prefix=api_prefix)
    app.include_router(reports_router, prefix=api_prefix)
    app.include_router(gst_router, prefix=api_prefix)
    app.include_router(inventory_router, prefix=api_prefix)
    app.include_router(banking_router, prefix=api_prefix)
    app.include_router(tds_router, prefix=api_prefix)
    app.include_router(costing_router, prefix=api_prefix)
    app.include_router(manufacturing_router, prefix=api_prefix)
    app.include_router(payroll_router, prefix=api_prefix)
    app.include_router(audit_router, prefix=api_prefix)

    return app


app = create_app()
