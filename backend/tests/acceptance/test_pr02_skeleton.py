"""PR-02 acceptance tests: health endpoint, request IDs, JSON logs, clock, CLI."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from typer.testing import CliRunner


def test_health_returns_ok(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_request_id_is_generated(client):
    response = client.get("/api/v1/health")
    assert response.headers.get("X-Request-ID")


def test_request_id_is_echoed_when_valid(client):
    response = client.get("/api/v1/health", headers={"X-Request-ID": "req-test-123"})
    assert response.headers["X-Request-ID"] == "req-test-123"


def test_openapi_document_lists_health(client):
    spec = client.get("/api/v1/openapi.json").json()
    assert spec["info"]["title"] == "Anometrics API"
    assert "/api/v1/health" in spec["paths"]


def test_logs_are_single_line_json(capsys):
    from anometrics.core.config import get_settings
    from anometrics.core.logging import configure_logging, get_logger

    get_settings.cache_clear()
    configure_logging(get_settings())
    get_logger("acceptance").info("hello_event", answer=42)

    lines = [line for line in capsys.readouterr().out.splitlines() if "hello_event" in line]
    assert lines, "expected a log line on stdout"
    record = json.loads(lines[-1])
    assert record["event"] == "hello_event"
    assert record["answer"] == 42
    assert record["level"] == "info"
    assert "timestamp" in record


def test_fixed_and_system_clock():
    from anometrics.core.clock import FixedClock, SystemClock

    moment = datetime(2026, 12, 16, 1, 0, tzinfo=timezone.utc)
    assert FixedClock(moment).now() == moment
    assert SystemClock().now().tzinfo is not None


def test_cli_version_command():
    from anometrics.cli import app

    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert "anometrics" in result.output.lower()
