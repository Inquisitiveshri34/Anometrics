"""Unit tests for the request-ID middleware."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("bad_id", ["has space", "x" * 65, "semi;colon"])
def test_invalid_request_id_is_replaced(client: TestClient, bad_id: str) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": bad_id})
    returned = response.headers["X-Request-ID"]
    assert returned != bad_id
    assert returned.startswith("req_")


def test_max_length_request_id_is_kept(client: TestClient) -> None:
    valid = "a" * 64
    response = client.get("/api/v1/health", headers={"X-Request-ID": valid})
    assert response.headers["X-Request-ID"] == valid


def test_request_finished_log_has_context(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    client.get("/api/v1/health", headers={"X-Request-ID": "req-log-1"})
    lines = [ln for ln in capsys.readouterr().out.splitlines() if "request_finished" in ln]
    assert lines, "expected a request_finished log line"
    record = json.loads(lines[-1])
    assert record["request_id"] == "req-log-1"
    assert record["status"] == 200
    assert record["method"] == "GET"
    assert record["path"] == "/api/v1/health"
    assert isinstance(record["duration_ms"], int | float)
