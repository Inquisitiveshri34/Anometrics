"""Shared pytest fixtures. Later PRs add database and API helpers to this file."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault("ANOMETRICS_ENV", "ci")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="rewrite tests/golden/alerts/*.txt from the current templates",
    )


@pytest.fixture
def update_golden(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--update-golden"))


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
def monkeypatch_session() -> Iterator[pytest.MonkeyPatch]:
    """A session-scoped MonkeyPatch, so fixture env changes are restored at the end."""
    patch = pytest.MonkeyPatch()
    yield patch
    patch.undo()


@pytest.fixture(scope="session")
def migrated_db_url(monkeypatch_session: pytest.MonkeyPatch) -> str:
    url = database_url_for_tests()
    ensure_database(url)
    monkeypatch_session.setenv("DATABASE_URL", url)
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


# --- API client (PR-11, authentication added in PR-17) ---------------------------------------
from fastapi.testclient import TestClient as _TestClient  # noqa: E402

TEST_USER_EMAIL = "tester@example.com"
TEST_USER_PASSWORD = "tester-password-123"


class ApiClient:
    """Prefixes /api/v1 and logs in as an admin test user linked to every account."""

    def __init__(self, client: _TestClient, engine: Engine) -> None:
        self.client = client
        self.engine = engine
        self._token: str | None = None

    def _ensure_user(self) -> None:
        from anometrics.core.security import hash_password

        with self.engine.begin() as conn:
            conn.execute(
                _text(
                    "INSERT INTO users (email, password_hash, is_admin) VALUES (:e, :h, true) "
                    "ON CONFLICT DO NOTHING"
                ),
                {"e": TEST_USER_EMAIL, "h": hash_password(TEST_USER_PASSWORD)},
            )
            conn.execute(
                _text(
                    "INSERT INTO user_accounts (user_id, account_id) "
                    "SELECT u.id, a.id FROM users u CROSS JOIN accounts a WHERE u.email = :e "
                    "ON CONFLICT DO NOTHING"
                ),
                {"e": TEST_USER_EMAIL},
            )

    def _login(self) -> None:
        response = self.client.post(
            "/api/v1/auth/login", json={"email": TEST_USER_EMAIL, "password": TEST_USER_PASSWORD}
        )
        assert response.status_code == 200, response.text
        self._token = response.json()["access_token"]

    def request(self, method: str, path: str, *, auth: bool = True, **kwargs: Any) -> Any:
        if auth:
            self._ensure_user()
            if self._token is None:
                self._login()
            headers = dict(kwargs.pop("headers", None) or {})
            headers.setdefault("Authorization", f"Bearer {self._token}")
            kwargs["headers"] = headers
        return self.client.request(method, "/api/v1" + path, **kwargs)

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Any:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> Any:
        return self.request("PUT", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> Any:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> Any:
        return self.request("DELETE", path, **kwargs)


@pytest.fixture
def api(db: Engine) -> Iterator[ApiClient]:
    reset_app_caches()
    from anometrics.main import create_app

    with _TestClient(create_app()) as test_client:
        yield ApiClient(test_client, db)
