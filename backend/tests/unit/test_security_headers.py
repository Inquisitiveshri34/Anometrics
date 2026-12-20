from fastapi import FastAPI
from fastapi.testclient import TestClient

from anometrics.api.security_headers import HSTS_VALUE, SecurityHeadersMiddleware


def _client(hsts: bool) -> TestClient:
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware, hsts=hsts)

    @app.get("/ping")
    def ping() -> dict[str, str]:
        return {"ok": "yes"}

    return TestClient(app)


def test_headers_added_without_hsts_locally() -> None:
    response = _client(False).get("/ping")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "same-origin"
    assert response.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in response.headers


def test_hsts_added_in_cloud() -> None:
    assert _client(True).get("/ping").headers["strict-transport-security"] == HSTS_VALUE
