# PR-04 — Database models, migrations and calculated view

| Field | Value |
| --- | --- |
| Milestone | M1 Data foundation |
| Branch | `db/initial-schema` |
| Backlog | AN-010, AN-011 |
| Requirements | FR-05, FR-06 (schema), DF-1, NFR-02 |
| Depends on | PR-02, PR-03 |
| Size | M |

## 1. Goal

Create the first part of the schema from `docs/architecture/database-design.md` as SQLAlchemy models and reversible Alembic migrations, plus the integration-test infrastructure every later PR uses.

## 2. Context

Backend skeleton and compose stack exist. No database code yet. Alert-related tables (`anomalies`, `alerts`, `alert_events`, `notifications`, `campaign_mutes`) are **not** part of this PR (they arrive in PR-10).

## 3. Files

**Add**

| File | Content / responsibility |
| --- | --- |
| `backend/alembic.ini` | `script_location = anometrics/db/migrations`; `sqlalchemy.url` left empty |
| `backend/anometrics/db/__init__.py` | empty |
| `backend/anometrics/db/base.py` | `class Base(DeclarativeBase)` with a constraint naming convention; mixins for `created_at`/`updated_at` (`server_default=func.now()`) |
| `backend/anometrics/db/session.py` | `@lru_cache get_engine() -> Engine` (from `get_settings().database_url`, `pool_pre_ping=True`); `@lru_cache get_session_factory() -> sessionmaker[Session]`; `session_scope()` context manager (commit/rollback) |
| `backend/anometrics/db/models/__init__.py` | Imports every model |
| `backend/anometrics/db/models/users.py` | `User`, `RefreshToken`, `LoginAttempt` |
| `backend/anometrics/db/models/accounts.py` | `Account`, `UserAccount` |
| `backend/anometrics/db/models/campaigns.py` | `Campaign` |
| `backend/anometrics/db/models/metrics.py` | `DailyMetric` |
| `backend/anometrics/db/models/settings.py` | `DetectionSettings`, `SettingsHistory` |
| `backend/anometrics/db/models/jobs.py` | `JobRun` |
| `backend/anometrics/db/views.py` | `V_CAMPAIGN_DAILY_SQL` (exact SQL from database-design §4) |
| `backend/anometrics/db/migrations/env.py`, `script.py.mako` | Use `config.get_main_option("sqlalchemy.url")` if non-empty, otherwise `get_settings().database_url`; `target_metadata = Base.metadata` |
| `backend/anometrics/db/migrations/versions/20270101_0001_users_auth.py` | `users` (+ unique index on `lower(email)`), `refresh_tokens`, `login_attempts` |
| `.../20270101_0002_accounts_settings.py` | `accounts`, `user_accounts`, `detection_settings`, `settings_history` |
| `.../20270101_0003_campaigns_metrics.py` | `campaigns`, `daily_metrics`, view `v_campaign_daily` |
| `.../20270101_0004_job_runs.py` | `job_runs`; FK `daily_metrics.last_run_id → job_runs.id ON DELETE SET NULL`; indexes |
| `backend/tests/helpers/__init__.py` | empty |
| `backend/tests/helpers/db.py` | **Exact content, §5.1** |
| `backend/tests/acceptance/test_pr04_schema.py` | **Locked, §5.3** |
| `backend/tests/integration/__init__.py` | empty |
| `scripts/verify/pr-04.sh` | **Exact content, §6** |

**Schema rules (apply to every table in this PR)**

- Columns, types, nullability, defaults and CHECK constraints exactly as in `docs/architecture/database-design.md` §3.
- UUID primary keys use `server_default=text("gen_random_uuid()")`.
- Every `created_at`, `updated_at`, `ingested_at`, `attempted_at`, `changed_at` has `server_default=now()`.
- Boolean/integer columns with documented defaults have **server** defaults (so raw SQL inserts work): e.g. `daily_metrics.is_filled false`, `revision 0`; `users.is_admin false`, `is_active true`; `accounts.is_active true`; every `detection_settings` column default from §3.8; `job_runs` counters `0`, `trigger 'manual'`.
- Enumerations are `TEXT` + `CHECK (... IN (...))`.
- Delete behaviour exactly as database-design §2.1 (CASCADE / RESTRICT / SET NULL).
- The migration creating `v_campaign_daily` drops it in `downgrade`.

**Modify**

| File | Change |
| --- | --- |
| `backend/pyproject.toml` | Add `sqlalchemy>=2`, `alembic`, `psycopg[binary]>=3` |
| `backend/anometrics/core/config.py` | Add `database_url` (default `postgresql+psycopg://anometrics:anometrics@localhost:5432/anometrics`) and `database_url_test` (default same host, db `anometrics_test`) |
| `backend/anometrics/cli.py` | Sub-app `db` with `upgrade` (to head) and `downgrade REV` |
| `backend/tests/conftest.py` | Append the database fixtures, **exact content §5.2** |
| `docker-compose.yml` | `api` command runs `anometrics db upgrade && uvicorn …` when `ANOMETRICS_ENV=local` |
| `.github/workflows/ci.yml` | New job `backend-integration`: service `postgres:16` with `POSTGRES_USER/PASSWORD/DB = anometrics`, port 5432, health check; env `DATABASE_URL_TEST=postgresql+psycopg://anometrics:anometrics@localhost:5432/anometrics_test`; runs `uv run pytest -m integration` |
| `Makefile` | `migrate` → `docker compose exec -T api anometrics db upgrade`; `test-int` → `cd backend && uv run pytest -m integration`; `test` → `test-unit` then `test-int` |
| `docs/architecture/database-design.md` | §8: final revision file names |
| `CHANGELOG.md` | Unreleased: "Initial database schema and migrations" |

## 4. Implementation notes

- Keep models faithful to the SQL; the tests use **raw SQL** against the tables, so column names must match the design exactly.
- Do not add the alert tables yet.

## 5. Tests

### 5.1 Database test helpers — create exactly

`backend/tests/helpers/db.py`

```python
"""Helpers for tests that need a real PostgreSQL database."""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_TEST_URL = "postgresql+psycopg://anometrics:anometrics@localhost:5432/anometrics_test"


def database_url_for_tests() -> str:
    return os.environ.get("DATABASE_URL_TEST", DEFAULT_TEST_URL)


def ensure_database(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": target.database}
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    finally:
        admin.dispose()


def alembic_config(url: str):
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "anometrics" / "db" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def reset_app_caches() -> None:
    from anometrics.core.config import get_settings

    get_settings.cache_clear()
    try:
        from anometrics.db import session as db_session
    except ImportError:
        return
    for name in ("get_engine", "get_session_factory"):
        fn = getattr(db_session, name, None)
        if fn is not None and hasattr(fn, "cache_clear"):
            if name == "get_engine":
                try:
                    fn().dispose()
                except Exception:  # noqa: BLE001 - engine may not exist yet
                    pass
            fn.cache_clear()


def truncate_all(engine: Engine) -> None:
    with engine.begin() as conn:
        tables = conn.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        ).scalars().all()
        if tables:
            quoted = ", ".join(f'"{name}"' for name in tables)
            conn.execute(text(f"TRUNCATE {quoted} RESTART IDENTITY CASCADE"))
```

### 5.2 Append to `backend/tests/conftest.py` — exact content

```python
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
```

### 5.3 Locked acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr04_schema.py`

```python
"""PR-04 acceptance tests: schema, constraints, delete behaviour, calculated view, migrations."""
from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "users", "refresh_tokens", "login_attempts", "accounts", "user_accounts",
    "detection_settings", "settings_history", "campaigns", "daily_metrics", "job_runs",
}


def _account(sql, external_id="ACC1"):
    return sql(
        "INSERT INTO accounts (source, external_id, name, currency_code, time_zone) "
        "VALUES ('dataset', :e, 'Test account', 'INR', 'Asia/Kolkata') RETURNING id",
        e=external_id,
    )[0]["id"]


def _campaign(sql, account_id, external_id="C1", status="ENABLED"):
    return sql(
        "INSERT INTO campaigns (account_id, external_id, name, status) "
        "VALUES (:a, :e, 'Campaign X', :s) RETURNING id",
        a=account_id, e=external_id, s=status,
    )[0]["id"]


def _metric(sql, campaign_id, day="2026-12-16", impressions=1000, clicks=40,
            cost_micros=400_000_000, conversions=4, value_micros=2_000_000_000):
    sql(
        "INSERT INTO daily_metrics (campaign_id, metric_date, impressions, clicks, cost_micros, "
        "conversions, conversion_value_micros) VALUES (:c, :d, :i, :k, :m, :v, :w)",
        c=campaign_id, d=day, i=impressions, k=clicks, m=cost_micros, v=conversions, w=value_micros,
    )


def test_expected_tables_exist(sql):
    names = {r["tablename"] for r in sql("SELECT tablename FROM pg_tables WHERE schemaname='public'")}
    assert EXPECTED_TABLES <= names


def test_calculated_view_exists(sql):
    views = {r["viewname"] for r in sql("SELECT viewname FROM pg_views WHERE schemaname='public'")}
    assert "v_campaign_daily" in views


def test_view_computes_ratios_from_counts(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp)
    row = sql("SELECT * FROM v_campaign_daily WHERE campaign_id = :c", c=camp)[0]
    assert Decimal(str(row["cost"])) == Decimal("400")
    assert float(row["ctr"]) == pytest.approx(0.04)
    assert float(row["cpc"]) == pytest.approx(10.0)
    assert float(row["cvr"]) == pytest.approx(0.1)
    assert float(row["cpa"]) == pytest.approx(100.0)
    assert float(row["roas"]) == pytest.approx(5.0)
    assert row["is_filled"] is False


def test_view_returns_null_on_division_by_zero(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp, impressions=0, clicks=0, cost_micros=0, conversions=0, value_micros=0)
    row = sql("SELECT ctr, cpc, cvr, cpa, roas FROM v_campaign_daily WHERE campaign_id = :c", c=camp)[0]
    assert all(value is None for value in row.values())


def test_daily_metrics_defaults(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp)
    row = sql("SELECT is_filled, revision, ingested_at, updated_at FROM daily_metrics")[0]
    assert row["is_filled"] is False and row["revision"] == 0
    assert row["ingested_at"] is not None and row["updated_at"] is not None


def test_negative_counts_are_rejected(sql):
    camp = _campaign(sql, _account(sql))
    with pytest.raises(IntegrityError):
        _metric(sql, camp, clicks=-1)


def test_duplicate_campaign_day_is_rejected(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp)
    with pytest.raises(IntegrityError):
        _metric(sql, camp)


def test_unknown_campaign_status_is_rejected(sql):
    with pytest.raises(IntegrityError):
        _campaign(sql, _account(sql), status="RUNNING")


def test_detection_settings_defaults(sql):
    acc = _account(sql)
    sql("INSERT INTO detection_settings (account_id) VALUES (:a)", a=acc)
    row = sql("SELECT * FROM detection_settings WHERE account_id = :a", a=acc)[0]
    assert row["method"] == "zscore"
    assert row["window_days"] == 14
    assert float(row["threshold"]) == pytest.approx(3.0)
    assert row["min_history_days"] == 7
    assert row["lookback_days"] == 3
    assert row["conversion_lag_days"] == 2
    assert row["email_min_severity"] == "warning"
    assert row["in_app_enabled"] is True and row["email_enabled"] is True


def test_detection_settings_threshold_out_of_range_is_rejected(sql):
    acc = _account(sql)
    with pytest.raises(IntegrityError):
        sql("INSERT INTO detection_settings (account_id, threshold) VALUES (:a, 9.0)", a=acc)


def test_campaign_with_metrics_cannot_be_deleted(sql):
    camp = _campaign(sql, _account(sql))
    _metric(sql, camp)
    with pytest.raises(IntegrityError):
        sql("DELETE FROM campaigns WHERE id = :c", c=camp)


def test_deleting_user_cascades_to_links(sql):
    acc = _account(sql)
    user = sql("INSERT INTO users (email, password_hash) VALUES ('meera@example.com', 'x') RETURNING id")[0]["id"]
    sql("INSERT INTO user_accounts (user_id, account_id) VALUES (:u, :a)", u=user, a=acc)
    sql("DELETE FROM users WHERE id = :u", u=user)
    assert sql("SELECT count(*) AS n FROM user_accounts")[0]["n"] == 0


def test_email_is_unique_case_insensitively(sql):
    sql("INSERT INTO users (email, password_hash) VALUES ('meera@example.com', 'x')")
    with pytest.raises(IntegrityError):
        sql("INSERT INTO users (email, password_hash) VALUES ('MEERA@example.com', 'x')")


def test_job_run_status_is_checked(sql):
    with pytest.raises(IntegrityError):
        sql("INSERT INTO job_runs (job_type, status, started_at) VALUES ('ingest', 'exploded', now())")


def test_migrations_downgrade_and_upgrade(migrated_db_url):
    from alembic import command

    from tests.helpers.db import alembic_config

    cfg = alembic_config(migrated_db_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_cli_db_upgrade_is_idempotent(cli):
    cli("db", "upgrade")
    cli("db", "upgrade")
```

### 5.4 Additional tests you must write

- `backend/tests/integration/test_session.py`: `session_scope()` commits on success and rolls back on exception.

## 6. Verify script — create exactly

`scripts/verify/pr-04.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-04 verification =="
need docker

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate compose database" make migrate
step "lint" make lint
step "all tests (unit + integration)" make test
step "PR-04 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr04_schema.py -q"

tables="$(psql_q "SELECT string_agg(tablename, ',' ORDER BY tablename) FROM pg_tables WHERE schemaname='public'")"
for t in accounts campaigns daily_metrics detection_settings job_runs login_attempts refresh_tokens settings_history user_accounts users; do
  expect_contains "table $t in compose db" "$tables" "$t"
done
expect_eq "view v_campaign_daily in compose db" \
  "$(psql_q "SELECT count(*) FROM pg_views WHERE viewname='v_campaign_daily'")" "1"
expect_eq "alembic at head (4 revisions applied)" \
  "$(psql_q "SELECT count(*) FROM alembic_version")" "1"

echo "All PR-04 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-04.sh` | All PASS |
| 2 | `docker compose exec db psql -U anometrics -c '\d daily_metrics'` | Columns and constraints match database-design §3.7 |
| 3 | Push | New `backend-integration` job green; make it a required check |

## 8. PR description (paste)

> **PR-04 — Initial schema.** SQLAlchemy models and 4 Alembic revisions (users/auth, accounts/settings, campaigns/metrics + `v_campaign_daily`, job runs), DB test infrastructure (`tests/helpers/db.py`, `db`/`sql`/`cli` fixtures), CI integration job. Linked: AN-010, AN-011. Tested: `make test`, `bash scripts/verify/pr-04.sh` all PASS. Locked test changes: none.
