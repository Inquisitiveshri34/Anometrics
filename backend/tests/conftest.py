"""Shared pytest fixtures. Later PRs add database and API helpers to this file."""
from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault("ANOMETRICS_ENV", "ci")


@pytest.fixture
def app() -> FastAPI:
    from anometrics.core.config import get_settings

    get_settings.cache_clear()
    from anometrics.main import create_app

    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


# --- Database fixtures (added in PR-04) -------------------------------------------------------
from collections.abc import Callable  # noqa: E402
from typing import Any  # noqa: E402

from sqlalchemy import create_engine as _create_engine  # noqa: E402
from sqlalchemy import text as _text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from tests.helpers.db import (  # noqa: E402
    alembic_config,
    ensure_database,
    reset_app_caches,
    database_url_for_tests,
    truncate_all,
)


@pytest.fixture(scope="session")
def migrated_db_url() -> str:
    url = database_url_for_tests()
    ensure_database(url)
    os.environ["DATABASE_URL"] = url
    reset_app_caches()
    from alembic import command

    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
def db(migrated_db_url: str) -> Iterator[Engine]:
    engine = _create_engine(migrated_db_url)
    truncate_all(engine)
    reset_app_caches()
    yield engine
    truncate_all(engine)
    reset_app_caches()
    engine.dispose()


@pytest.fixture
def sql(db: Engine) -> Callable[..., list[dict[str, Any]]]:
    def run(statement: str, **params: Any) -> list[dict[str, Any]]:
        with db.begin() as conn:
            result = conn.execute(_text(statement), params)
            return [dict(row._mapping) for row in result] if result.returns_rows else []

    return run


@pytest.fixture
def cli(db: Engine) -> Callable[..., Any]:
    from typer.testing import CliRunner

    from anometrics.cli import app as cli_app

    runner = CliRunner()

    def invoke(*args: object, expect_exit: int | None = 0) -> Any:
        result = runner.invoke(cli_app, [str(arg) for arg in args])
        if expect_exit is not None:
            assert result.exit_code == expect_exit, (
                f"exit code {result.exit_code}\n{result.output}\n{result.exception!r}"
            )
        return result

    return invoke
