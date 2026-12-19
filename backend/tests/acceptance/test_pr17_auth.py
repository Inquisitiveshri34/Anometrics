"""PR-17 acceptance tests: login, cookies, lockout, refresh rotation, logout, scope, route coverage."""
from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.routing import APIRoute

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration

PASSWORD = "correct-horse-battery"
CSRF = {"X-Requested-With": "anometrics"}
PUBLIC_PATHS = {"/api/v1/health", "/api/v1/ready", "/api/v1/auth/login", "/api/v1/auth/refresh",
                "/api/v1/auth/logout"}


@pytest.fixture
def users(tmp_path, cli, sql):
    quick_seed(cli, tmp_path)
    cli("users", "add", "meera@example.com", "--password", PASSWORD)
    cli("users", "add", "arjun@example.com", "--password", PASSWORD)
    cli("users", "link", "meera@example.com", "--account", "ACC1")
    cli("users", "link", "arjun@example.com", "--account", "ACC2")
    return sql


def _login(api, email="meera@example.com", password=PASSWORD):
    return api.post("/auth/login", auth=False, json={"email": email, "password": password})


def _bearer(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_cli_rejects_duplicate_user(users, cli):
    result = cli("users", "add", "meera@example.com", "--password", PASSWORD, expect_exit=1)
    assert "already exists" in result.output


def test_login_returns_token_and_secure_refresh_cookie(users, api):
    response = _login(api)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "Bearer" and body["expires_in"] == 900 and body["access_token"]
    assert body["user"]["email"] == "meera@example.com" and body["user"]["is_admin"] is False
    cookie = response.headers["set-cookie"]
    assert "am_refresh=" in cookie
    assert "httponly" in cookie.lower()
    assert "samesite=strict" in cookie.lower()
    assert "path=/api/v1/auth" in cookie.lower()


def test_wrong_password_and_unknown_email_look_identical(users, api):
    wrong = _login(api, password="nope-nope-nope")
    unknown = _login(api, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["code"] == unknown.json()["code"] == "INVALID_CREDENTIALS"
    assert wrong.json()["title"] == unknown.json()["title"] == "Email or password is incorrect"
    assert "set-cookie" not in wrong.headers


def test_lockout_after_five_failures(users, api):
    for _ in range(5):
        assert _login(api, password="wrong-password-1").status_code == 401
    locked = _login(api)
    assert locked.status_code == 429 and locked.json()["code"] == "TOO_MANY_ATTEMPTS"


def test_data_routes_require_a_token(users, api):
    response = api.get("/accounts", auth=False)
    assert response.status_code == 401 and response.json()["code"] == "UNAUTHENTICATED"


def test_expired_token_is_rejected_with_specific_code(users, api, sql):
    from anometrics.core.security import create_access_token

    user_id = sql("SELECT id FROM users WHERE email='meera@example.com'")[0]["id"]
    token = create_access_token(user_id, is_admin=False, ttl=timedelta(seconds=-5))
    response = api.get("/accounts", auth=False, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401 and response.json()["code"] == "TOKEN_EXPIRED"


def test_refresh_rotates_and_reuse_revokes_the_family(users, api):
    _login(api)
    first_cookie = api.client.cookies.get("am_refresh")
    refreshed = api.post("/auth/refresh", auth=False, headers=CSRF)
    assert refreshed.status_code == 200 and refreshed.json()["access_token"]
    second_cookie = api.client.cookies.get("am_refresh")
    assert second_cookie and second_cookie != first_cookie

    api.client.cookies.clear()
    reuse = api.post("/auth/refresh", auth=False, headers={**CSRF, "Cookie": f"am_refresh={first_cookie}"})
    assert reuse.status_code == 401                                                 # reuse detected

    api.client.cookies.clear()
    after = api.post("/auth/refresh", auth=False, headers={**CSRF, "Cookie": f"am_refresh={second_cookie}"})
    assert after.status_code == 401                                                 # family revoked


def test_refresh_requires_csrf_header(users, api):
    _login(api)
    response = api.post("/auth/refresh", auth=False)
    assert response.status_code == 403 and response.json()["code"] == "CSRF_CHECK_FAILED"


def test_expired_refresh_token_fails(users, api, sql):
    _login(api)
    sql("UPDATE refresh_tokens SET expires_at = now() - interval '1 minute'")
    assert api.post("/auth/refresh", auth=False, headers=CSRF).status_code == 401


def test_logout_revokes_refresh(users, api):
    _login(api)
    assert api.post("/auth/logout", auth=False, headers=CSRF).status_code == 204
    assert api.post("/auth/refresh", auth=False, headers=CSRF).status_code == 401


def test_me_and_scoped_account_list(users, api):
    headers = _bearer(_login(api))
    me = api.get("/me", auth=False, headers=headers).json()
    assert me["email"] == "meera@example.com" and [a["name"] for a in me["accounts"]] == ["Décor Store"]
    names = [a["name"] for a in api.get("/accounts", auth=False, headers=headers).json()["items"]]
    assert names == ["Décor Store"]


def test_other_users_resources_are_not_found(users, api, sql):
    headers = _bearer(_login(api))
    acc2 = str(sql("SELECT id FROM accounts WHERE external_id='ACC2'")[0]["id"])
    c3 = str(sql("SELECT id FROM campaigns WHERE external_id='C3'")[0]["id"])
    alert = str(sql("SELECT a.id FROM alerts a JOIN accounts acc ON acc.id = a.account_id "
                    "WHERE acc.external_id='ACC2' LIMIT 1")[0]["id"])
    for path in (f"/accounts/{acc2}", f"/accounts/{acc2}/kpis", f"/accounts/{acc2}/campaigns",
                 f"/campaigns/{c3}", f"/campaigns/{c3}/series?metric=cost", f"/alerts/{alert}"):
        response = api.get(path, auth=False, headers=headers)
        assert response.status_code == 404, path
    listed = api.get("/alerts", auth=False, headers=headers, params={"account_id": acc2}).json()
    assert listed["items"] == []


def test_every_non_public_route_requires_a_user(app):
    from anometrics.api.deps import get_current_user

    def calls(dependant):
        for dep in dependant.dependencies:
            yield dep.call
            yield from calls(dep)

    def flatten(routes, prefix=""):
        # FastAPI >= 0.16x wraps included routers (`_IncludedRouter`) instead of listing their routes.
        for route in routes:
            if isinstance(route, APIRoute):
                yield prefix + route.path, route
            elif hasattr(route, "original_router"):
                yield from flatten(route.original_router.routes, prefix + route.include_context.prefix)

    checked = 0
    for path, route in flatten(app.routes):
        if path.startswith("/api/v1") and path not in PUBLIC_PATHS:
            assert get_current_user in set(calls(route.dependant)), f"{path} is not protected"
            checked += 1
    assert checked >= 8
