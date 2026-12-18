"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI

from anometrics import __version__
from anometrics.api.middleware import RequestIdMiddleware
from anometrics.api.routers import health
from anometrics.core.config import get_settings
from anometrics.core.logging import configure_logging


def create_app() -> FastAPI:
    configure_logging(get_settings())
    app = FastAPI(
        title="Anometrics API",
        version=__version__,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
    )
    app.add_middleware(RequestIdMiddleware)
    app.include_router(health.router, prefix="/api/v1")
    return app
