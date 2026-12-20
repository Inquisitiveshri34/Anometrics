"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from anometrics import __version__
from anometrics.api.errors import register_error_handlers
from anometrics.api.middleware import RequestIdMiddleware
from anometrics.api.routers import (
    accounts,
    admin,
    alerts,
    auth,
    campaigns,
    health,
    job_runs,
    me,
    notifications,
    status,
)
from anometrics.api.routers import settings as settings_router
from anometrics.api.security_headers import SecurityHeadersMiddleware
from anometrics.core.config import get_settings
from anometrics.core.logging import configure_logging


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)
    app = FastAPI(
        title="Anometrics API",
        version=__version__,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
    )
    register_error_handlers(app)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.anometrics_env == "cloud")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.app_base_url],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(me.router, prefix="/api/v1")
    app.include_router(accounts.router, prefix="/api/v1")
    app.include_router(campaigns.router, prefix="/api/v1")
    app.include_router(alerts.router, prefix="/api/v1")
    app.include_router(notifications.router, prefix="/api/v1")
    app.include_router(settings_router.router, prefix="/api/v1")
    app.include_router(job_runs.router, prefix="/api/v1")
    app.include_router(status.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    return app
