"""PR-17 extra tests: Secure cookie, tampered tokens, admin guard, route protection, CLI."""

from __future__ import annotations

import re

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from tests.helpers.db import reset_app_caches
from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration

PASSWORD = "correct-horse-battery"
CSRF = {"X-Requested-With": "anometrics"}
PUBLIC = {
    "/api/v1/health",
    "/api/v1/ready",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
}


@pytest.fixture
def meera(cli, sql):
    cli("users", "add", "meera@example.com", "--password", PASSWORD)
    return sql


def _login(api, email="meera@example.com", password=PASSWORD):
    return api.post("/auth/login", auth=False, json={"email": email, "password": password})


def test_cookie_is_secure_in_the_cloud(meera, monkeypatch):
    monkeypatch.setenv("ANOMETRICS_ENV", "cloud")
    monkeypatch.setenv("JWT_SIGNING_KEY", "cloud-test-key-cloud-test-key-cloud-test")
    reset_app_caches()
    from anometrics.main import create_app

    with TestClient(create_app()) as client:
        response = client.post(
            "/api/v1/auth/login", json={"email": "meera@example.com", "password": PASSWORD}
        )
    assert response.status_code == 200
    assert "secure" in response.headers["set-cookie"].lower()
    reset_app_caches()


def test_cookie_is_not_secure_locally(meera, api):
    assert "secure" not in _login(api).headers["set-cookie"].lower()


def test_cloud_refuses_to_start_without_a_signing_key(monkeypatch):
    monkeypatch.setenv("ANOMETRICS_ENV", "cloud")
    monkeypatch.delenv("JWT_SIGNING_KEY", raising=False)
    reset_app_caches()
    from anometrics.main import create_app

    with pytest.raises(ValueError, match="JWT_SIGNING_KEY"):
        create_app()
    reset_app_caches()


def test_tampered_token_is_unauthenticated(meera, api):
    token = _login(api).json()["access_token"]
    head, payload, signature = token.split(".")
    flipped = "A" if signature[0] != "A" else "B"
    forged = ".".join([head, payload, flipped + signature[1:]])
    response = api.get("/me", auth=False, headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401 and response.json()["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("header", ["", "Bearer", "Bearer ", "Basic abc", "abc"])
def test_malformed_authorization_header_is_unauthenticated(meera, api, header):
    response = api.get("/me", auth=False, headers={"Authorization": header})
    assert response.status_code == 401 and response.json()["code"] == "UNAUTHENTICATED"


def test_token_of_a_deactivated_user_is_rejected(meera, api, sql):
    token = _login(api).json()["access_token"]
    sql("UPDATE users SET is_active = false")
    response = api.get("/me", auth=False, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_require_admin_returns_403_for_non_admins(meera, api, cli):
    from anometrics.api.deps import require_admin

    cli("users", "add", "boss@example.com", "--password", PASSWORD, "--admin")
    api.client.app.add_api_route(
        "/api/v1/_admin_probe", lambda: {"ok": True}, dependencies=[Depends(require_admin)]
    )
    member = {"Authorization": f"Bearer {_login(api).json()['access_token']}"}
    boss = {"Authorization": f"Bearer {_login(api, 'boss@example.com').json()['access_token']}"}

    denied = api.get("/_admin_probe", auth=False, headers=member)
    assert denied.status_code == 403 and denied.json()["code"] == "FORBIDDEN"
    assert api.get("/_admin_probe", auth=False, headers=boss).status_code == 200


def test_every_documented_path_rejects_anonymous_requests(api):
    """Walks the OpenAPI document, so it does not depend on how routers are mounted."""
    paths = api.client.get("/api/v1/openapi.json").json()["paths"]
    checked = 0
    for path, operations in paths.items():
        if path in PUBLIC:
            continue
        url = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path)
        for method in operations:
            response = api.client.request(method.upper(), url)
            assert response.status_code == 401, (
                f"{method.upper()} {path} answered {response.status_code}"
            )
            checked += 1
    assert checked >= 8


def test_new_links_apply_immediately(meera, api, cli, tmp_path):
    quick_seed(cli, tmp_path)
    headers = {"Authorization": f"Bearer {_login(api).json()['access_token']}"}
    assert api.get("/accounts", auth=False, headers=headers).json()["items"] == []
    cli("users", "link", "meera@example.com", "--account", "ACC1")
    names = [a["name"] for a in api.get("/accounts", auth=False, headers=headers).json()["items"]]
    assert names == ["Décor Store"]


def test_me_without_links_has_no_accounts(meera, api):
    headers = {"Authorization": f"Bearer {_login(api).json()['access_token']}"}
    me = api.get("/me", auth=False, headers=headers).json()
    assert me["accounts"] == [] and me["is_admin"] is False


def test_email_is_case_insensitive(meera, api):
    assert _login(api, email="  Meera@Example.COM ").status_code == 200


def test_successful_login_resets_the_lockout_count(meera, api):
    for _ in range(4):
        assert _login(api, password="wrong-password-1").status_code == 401
    assert _login(api).status_code == 200
    for _ in range(4):
        assert _login(api, password="wrong-password-1").status_code == 401
    assert _login(api).status_code == 200


def test_unknown_email_is_locked_out_too(meera, api):
    for _ in range(5):
        assert _login(api, email="ghost@example.com").status_code == 401
    assert _login(api, email="ghost@example.com").status_code == 429


def test_logout_without_cookie_is_ok_and_csrf_checked(meera, api):
    assert api.post("/auth/logout", auth=False, headers=CSRF).status_code == 204
    assert api.post("/auth/logout", auth=False).status_code == 403


def test_refresh_without_cookie_is_unauthenticated(meera, api):
    response = api.post("/auth/refresh", auth=False, headers=CSRF)
    assert response.status_code == 401 and response.json()["code"] == "UNAUTHENTICATED"


def test_refresh_tokens_are_stored_hashed(meera, api, sql):
    _login(api)
    cookie = api.client.cookies.get("am_refresh")
    rows = sql("SELECT token_hash FROM refresh_tokens")
    assert len(rows) == 1 and rows[0]["token_hash"] != cookie and len(rows[0]["token_hash"]) == 64


def test_rotation_keeps_the_family(meera, api, sql):
    _login(api)
    api.post("/auth/refresh", auth=False, headers=CSRF)
    rows = sql("SELECT family_id, revoked_at FROM refresh_tokens ORDER BY created_at")
    assert len(rows) == 2 and rows[0]["family_id"] == rows[1]["family_id"]
    assert rows[0]["revoked_at"] is not None and rows[1]["revoked_at"] is None


def test_cli_add_hashes_the_password_and_sets_admin(cli, sql):
    cli("users", "add", "boss@example.com", "--password", PASSWORD, "--admin")
    row = sql("SELECT password_hash, is_admin FROM users")[0]
    assert row["is_admin"] is True and row["password_hash"].startswith("$argon2id$")


def test_cli_add_prompts_for_a_missing_password(cli):
    from typer.testing import CliRunner

    from anometrics.cli import app as cli_app

    result = CliRunner().invoke(
        cli_app, ["users", "add", "prompted@example.com"], input=f"{PASSWORD}\n{PASSWORD}\n"
    )
    assert result.exit_code == 0, result.output


def test_cli_link_unknown_user_or_account_fails(meera, cli):
    assert cli("users", "link", "nobody@example.com", "--account", "ACC1", expect_exit=1)
    assert cli("users", "link", "meera@example.com", "--account", "NOPE", expect_exit=1)


def test_cli_link_is_repeatable_and_idempotent(meera, cli, sql, tmp_path):
    quick_seed(cli, tmp_path)
    cli("users", "link", "meera@example.com", "--account", "ACC1", "--account", "ACC2")
    cli("users", "link", "meera@example.com", "--account", "ACC1")
    assert sql("SELECT count(*) AS n FROM user_accounts")[0]["n"] == 2


def test_e2e_fixture_creates_the_users_and_is_idempotent(db, tmp_path, cli, sql):
    from anometrics.demo import seed_e2e_fixture

    quick_seed(cli, tmp_path)
    for _ in range(2):
        seed_e2e_fixture(db, "demo-password-123")
    links = sql(
        "SELECT u.email, array_agg(a.external_id ORDER BY a.external_id) AS accounts, u.is_admin "
        "FROM users u JOIN user_accounts ua ON ua.user_id = u.id "
        "JOIN accounts a ON a.id = ua.account_id GROUP BY u.email, u.is_admin ORDER BY u.email"
    )
    assert [(r["email"], r["accounts"], r["is_admin"]) for r in links] == [
        ("admin@example.com", ["ACC1", "ACC2"], True),
        ("arjun@example.com", ["ACC2"], False),
        ("meera@example.com", ["ACC1"], False),
        ("sana@example.com", ["ACC1", "ACC2"], False),
    ]


def test_out_of_scope_reads_are_404_never_403_and_match_unknown_ids(tmp_path, cli, api, sql):
    quick_seed(cli, tmp_path)
    cli("users", "add", "meera@example.com", "--password", PASSWORD)
    cli("users", "link", "meera@example.com", "--account", "ACC1")
    headers = {"Authorization": f"Bearer {_login(api).json()['access_token']}"}
    acc2 = str(sql("SELECT id FROM accounts WHERE external_id='ACC2'")[0]["id"])
    c3 = str(sql("SELECT id FROM campaigns WHERE external_id='C3'")[0]["id"])
    alert = str(
        sql(
            "SELECT a.id FROM alerts a JOIN accounts x ON x.id = a.account_id "
            "WHERE x.external_id='ACC2' LIMIT 1"
        )[0]["id"]
    )
    missing = "00000000-0000-0000-0000-000000000000"

    def paths(account, campaign, alert_id):
        return [
            f"/accounts/{account}",
            f"/accounts/{account}/kpis",
            f"/accounts/{account}/campaigns",
            f"/campaigns/{campaign}",
            f"/campaigns/{campaign}/series?metric=cost",
            f"/alerts/{alert_id}",
        ]

    foreign = [api.get(p, auth=False, headers=headers) for p in paths(acc2, c3, alert)]
    unknown = [api.get(p, auth=False, headers=headers) for p in paths(missing, missing, missing)]
    for out_of_scope, nothing in zip(foreign, unknown, strict=True):
        assert out_of_scope.status_code == nothing.status_code == 404
        assert out_of_scope.json()["code"] == nothing.json()["code"] == "NOT_FOUND"
        assert out_of_scope.json()["title"] == nothing.json()["title"]

    # List filters naming something out of scope return nothing, not an error.
    for params in ({"account_id": acc2}, {"campaign_id": c3}):
        listed = api.get("/alerts", auth=False, headers=headers, params=params)
        assert listed.status_code == 200 and listed.json()["items"] == []
