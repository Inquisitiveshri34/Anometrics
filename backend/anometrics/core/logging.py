"""Structured JSON logging with structlog."""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog
from structlog.typing import FilteringBoundLogger

from anometrics.core.config import Settings


class _StdoutProxy:
    """File-like object that always writes to the *current* ``sys.stdout``."""

    def write(self, data: str) -> int:
        return sys.stdout.write(data)

    def flush(self) -> None:
        sys.stdout.flush()


def configure_logging(settings: Settings) -> None:
    """Configure structlog to emit one JSON object per line on stdout. Safe to repeat."""
    level = logging.getLevelNamesMapping().get(settings.log_level.upper(), logging.INFO)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(file=_StdoutProxy()),  # type: ignore[arg-type]
        cache_logger_on_first_use=False,
    )


def get_logger(name: str) -> FilteringBoundLogger:
    # Initial values keep the logger lazy, so module-level loggers pick up the
    # configuration applied later by `configure_logging`.
    logger: FilteringBoundLogger = structlog.get_logger(component=name)
    return logger


def bind_context(**kwargs: Any) -> None:
    structlog.contextvars.bind_contextvars(**kwargs)


def clear_context() -> None:
    structlog.contextvars.clear_contextvars()


def bind_run(run_id: object) -> None:
    """Attach `run_id` to every following log line in this context."""
    bind_context(run_id=str(run_id))


def bind_account(account_id: object) -> None:
    """Attach `account_id` to every following log line in this context."""
    bind_context(account_id=str(account_id))


def unbind_account() -> None:
    structlog.contextvars.unbind_contextvars("account_id")
