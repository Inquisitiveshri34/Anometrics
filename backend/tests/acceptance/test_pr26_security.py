"""PR-26 acceptance tests: API security headers, CORS, no secrets or full recipient emails in responses."""
from __future__ import annotations

import json

import pytest

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration


def test_api_security_headers(api):
    response = api.get("/health", auth=False)
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "same-origin"
    assert "no-store" in response.headers["cache-control"]


def test_cors_allows_only_the_app_origin(api):
    allowed = api.client.options("/api/v1/accounts", headers={
        "Origin": "http://localhost:4200", "Access-Control-Request-Method": "GET"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:4200"
    denied = api.client.options("/api/v1/accounts", headers={
        "Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert denied.headers.get("access-control-allow-origin") != "http://evil.example"


def test_responses_never_contain_hashes_or_tokens(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert = str(sql("SELECT id FROM alerts LIMIT 1")[0]["id"])
    account = str(sql("SELECT id FROM accounts LIMIT 1")[0]["id"])
    bodies = [api.get(path).text for path in (
        "/me", "/accounts", f"/accounts/{account}/settings", f"/alerts/{alert}", "/alerts", "/job-runs")]
    for body in bodies:
        lowered = body.lower()
        assert "password_hash" not in lowered and "token_hash" not in lowered
        assert "$argon2" not in lowered


def test_email_recipients_are_masked(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    alert = sql("SELECT id, severity FROM alerts LIMIT 1")[0]
    sql("INSERT INTO notifications (alert_id, channel, recipient, alert_severity, status, attempts) "
        "VALUES (:a, 'email', 'meera@example.com', :s, 'sent', 1)", a=alert["id"], s=alert["severity"])
    body = api.get(f"/alerts/{alert['id']}").json()
    recipients = [n["recipient"] for n in body["notifications"] if n["channel"] == "email"]
    assert recipients == ["m***@example.com"]
    assert "meera@example.com" not in json.dumps(body)
