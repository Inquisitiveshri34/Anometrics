"""PR-23 acceptance tests: readiness endpoint and cloud configuration guard rails."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.helpers.db import reset_app_caches


@pytest.mark.integration
def test_ready_with_database(api):
    response = api.get("/ready", auth=False)
    assert response.status_code == 200 and response.json() == {"status": "ready"}


def test_ready_without_database_is_503(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none?connect_timeout=1")
    reset_app_caches()
    from anometrics.main import create_app

    with TestClient(create_app()) as client:
        response = client.get("/api/v1/ready")
    assert response.status_code == 503 and response.json()["code"] == "NOT_READY"
    assert client.get("/api/v1/health").status_code == 200
    reset_app_caches()


def test_cloud_requires_a_real_signing_key(monkeypatch):
    monkeypatch.setenv("ANOMETRICS_ENV", "cloud")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db.example:5432/anometrics")
    monkeypatch.delenv("JWT_SIGNING_KEY", raising=False)
    reset_app_caches()
    from anometrics.core.config import get_settings

    with pytest.raises(Exception, match="JWT_SIGNING_KEY"):
        get_settings()
    monkeypatch.setenv("JWT_SIGNING_KEY", "short")
    reset_app_caches()
    with pytest.raises(Exception, match="JWT_SIGNING_KEY"):
        get_settings()
    monkeypatch.setenv("ANOMETRICS_ENV", "ci")
    reset_app_caches()
