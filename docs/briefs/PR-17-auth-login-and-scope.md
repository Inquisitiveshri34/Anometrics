# PR-17 — Login, tokens, account scope and cross-account tests

| Field | Value |
| --- | --- |
| Milestone | M5 Product completeness |
| Branch | `auth/login-and-scope` |
| Backlog | AN-060 – AN-064 |
| Stories / requirements | US-01 – US-03; FR-15; NFR-03, NFR-04 |
| Depends on | PR-16 |
| Size | L |

## 1. Goal

Only authenticated users see data, and only for accounts linked to them — proven for **every** route. Login, silent refresh, logout and lockout work in the API and the UI. Existing tests keep passing by logging in automatically.

## 2. Context

Read `docs/architecture/api-design.md` §2–§3 and decision D18. Until now `get_scope()` returned every account.

## 3. Files

**Add (backend)**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/core/security.py` | `hash_password(pw) -> str` (argon2id), `verify_password(pw, hash) -> bool`, `create_access_token(user_id: UUID, *, is_admin: bool, ttl: timedelta \| None = None) -> str` (HS256, claims `sub`, `iat`, `exp`, `jti`, `adm`; default ttl 15 min; key from settings), `decode_access_token(token) -> TokenClaims` (raises `TokenExpired` / `TokenInvalid`), `new_refresh_token() -> str` (≥ 256-bit, URL-safe), `hash_refresh_token(token) -> str` (SHA-256 hex) |
| `backend/anometrics/repositories/users.py` | Users, links, refresh tokens (create, find by hash, rotate within a family, revoke family), login attempts |
| `backend/anometrics/services/auth.py` | `login` (identical failure for unknown email and wrong password; lockout after 5 failures in 10 minutes for that email → `TOO_MANY_ATTEMPTS`), `refresh` (rotation; reuse of a revoked token revokes the whole family → 401), `logout` |
| `backend/anometrics/api/schemas/auth.py` | `LoginRequest`, `LoginResponse`, `MeResponse` |
| `backend/anometrics/api/routers/auth.py` | `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout` |
| `backend/anometrics/api/routers/me.py` | `GET /me` → `{id, email, is_admin, accounts: [{id, name}]}` |
| `backend/tests/acceptance/test_pr17_auth.py` | **Locked, §5.2** |
| `backend/tests/unit/core/test_security_more.py` | Your tests (§5.4) |

**Add (frontend)**

| File | Responsibility |
| --- | --- |
| `frontend/src/app/core/auth/auth-session.ts` | Signals: `accessToken` (memory only), `user`; `login`, `logout`, `refresh` (sends `X-Requested-With: anometrics`) |
| `frontend/src/app/core/auth/auth-interceptor.ts` | Adds `Authorization`; on `401` with `code: TOKEN_EXPIRED` refreshes once and retries; on failure → `/login?next=…` |
| `frontend/src/app/core/auth/auth-guard.ts` | Protects the shell; on first load tries a silent refresh before redirecting |
| `frontend/src/app/features/login/login-page.ts/.html/.css` | Form: `login-email`, `login-password`, `login-submit`; errors in `login-error` (`role="alert"`) |
| `frontend/src/app/shared/components/not-found/not-found.ts/.html` | `data-testid="not-found"` "We couldn't find that page" — shown when a detail request returns 404 |
| User menu in the shell | `<button data-testid="user-menu">` showing the email; menu item `<button data-testid="logout">Log out</button>` |
| Unit specs | `auth-interceptor.spec.ts`, `auth-guard.spec.ts`, `login-page.spec.ts` |
| `frontend/e2e/tests/auth.spec.ts` | **Locked, §5.3** |
| `scripts/verify/pr-17.sh` | **Exact, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/api/deps.py` | Replace the temporary scope with `get_current_user` (401 `UNAUTHENTICATED` / `TOKEN_EXPIRED`), `get_scope` (linked account IDs), `require_admin` (403) |
| `backend/anometrics/api/routers/*.py` | Every data route depends on `get_current_user` (directly or via `get_scope`) and passes the scope down |
| `backend/anometrics/services/*.py` | Filter by scope; out-of-scope → `NotFound` (404) |
| `backend/anometrics/cli.py` | Sub-app `users`: `add EMAIL --password TEXT [--admin]` (exit 1 "already exists" on duplicates; prompt for the password when omitted), `link EMAIL --account EXTERNAL_ID` (repeatable) |
| `backend/anometrics/demo.py` | `--fixture e2e` (idempotent): users `meera@`, `arjun@`, `sana@`, `admin@example.com` with password `DEMO_PASSWORD`; links: meera→ACC1, arjun→ACC2, sana→ACC1+ACC2, admin→both (`is_admin`) |
| `backend/anometrics/core/config.py` | `jwt_signing_key` (required when `ANOMETRICS_ENV=cloud`; a fixed dev key is allowed for `local`/`ci`), `access_token_minutes=15`, `refresh_token_days=7`, `demo_password="demo-password-123"`, `cookie_secure` (True only when `ANOMETRICS_ENV=cloud`) |
| `backend/anometrics/main.py` | CORS `allow_credentials=True` for `APP_BASE_URL` |
| `backend/tests/conftest.py` | Replace `ApiClient` and the `api` fixture — **exact, §5.1** |
| `frontend/e2e/support/fixtures.ts` | Replace — **exact, §5.1** |
| `frontend/src/app/app.routes.ts` | `/login` (public); guard on the shell |
| `docker-compose.yml` | `api` env `JWT_SIGNING_KEY=dev-only-not-secret`, `DEMO_PASSWORD=demo-password-123` |
| `.env.example` | `JWT_SIGNING_KEY=`, `DEMO_PASSWORD=` |
| `openapi/openapi.json`, `frontend/src/app/core/api/schema.d.ts` | Regenerated (`make api-client`) |
| `CHANGELOG.md` | Unreleased: "Authentication, account scope, login UI" |

**Cookie:** name `am_refresh`, `HttpOnly`, `SameSite=Strict`, `Path=/api/v1/auth`, `Max-Age` 7 days, `Secure` when `cookie_secure`. `/auth/refresh` and `/auth/logout` require header `X-Requested-With: anometrics`, else 403 `CSRF_CHECK_FAILED`.

**Error codes:** `INVALID_CREDENTIALS` (401, title "Email or password is incorrect"), `TOO_MANY_ATTEMPTS` (429), `UNAUTHENTICATED` (401), `TOKEN_EXPIRED` (401), `FORBIDDEN` (403).

## 4. Implementation notes

- Refresh tokens are stored hashed with a `family_id`; rotation revokes the old token and inserts the new one in the same family.
- The scope is read from `user_accounts` on **every request** (no caching in the token), so new links apply immediately.
- Public routes: `/health`, `/ready` (PR-23), `/auth/login`, `/auth/refresh`, `/auth/logout`.

## 5. Tests

### 5.1 Support files — replace exactly

In `backend/tests/conftest.py`, **replace** the `ApiClient` class and the `api` fixture added in PR-11 with:

```python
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
```

**Replace** `frontend/e2e/support/fixtures.ts` with:

```ts
import AxeBuilder from '@axe-core/playwright';
import { expect, test as base, type Page } from '@playwright/test';

export const DEMO_PASSWORD = process.env['DEMO_PASSWORD'] ?? 'demo-password-123';
export type DemoUser = 'sana' | 'meera' | 'arjun' | 'admin';

type Options = { loginAs: DemoUser | null };
type Fixtures = { checkA11y: (target?: Page) => Promise<void> };

export const test = base.extend<Fixtures & Options>({
  loginAs: ['sana', { option: true }],
  page: async ({ page, loginAs }, use) => {
    if (loginAs) {
      const response = await page.request.post('/api/v1/auth/login', {
        data: { email: `${loginAs}@example.com`, password: DEMO_PASSWORD },
      });
      expect(response.ok(), `login as ${loginAs} failed: ${response.status()}`).toBeTruthy();
    }
    await use(page);
  },
  checkA11y: async ({ page }, use) => {
    await use(async (target?: Page) => {
      const results = await new AxeBuilder({ page: target ?? page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();
      const serious = results.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
      expect(serious, JSON.stringify(serious.map((v) => ({ id: v.id, nodes: v.nodes.map((n) => n.target) })), null, 2)).toEqual([]);
    });
  },
});

export { expect };
```

### 5.2 Locked backend acceptance tests — create exactly, never edit

`backend/tests/acceptance/test_pr17_auth.py`

```python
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

    checked = 0
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/v1") and route.path not in PUBLIC_PATHS:
            assert get_current_user in set(calls(route.dependant)), f"{route.path} is not protected"
            checked += 1
    assert checked >= 8
```

### 5.3 Locked E2E test — create exactly, never edit

`frontend/e2e/tests/auth.spec.ts`

```ts
import { DEMO_PASSWORD, expect, test } from '../support/fixtures';

test.describe('signed out', () => {
  test.use({ loginAs: null });

  test('E2E-01: logging in shows only the linked accounts', async ({ page, checkA11y }) => {
    await page.goto('/overview');
    await expect(page).toHaveURL(/\/login/);
    await checkA11y();
    await page.getByTestId('login-email').fill('meera@example.com');
    await page.getByTestId('login-password').fill(DEMO_PASSWORD);
    await page.getByTestId('login-submit').click();
    await expect(page).toHaveURL(/\/overview/);
    await expect(page.getByTestId('account-switcher').locator('option')).toHaveText(['Décor Store']);
  });

  test('a wrong password shows a clear message', async ({ page }) => {
    await page.goto('/login');
    await page.getByTestId('login-email').fill('meera@example.com');
    await page.getByTestId('login-password').fill('definitely-wrong');
    await page.getByTestId('login-submit').click();
    await expect(page.getByTestId('login-error')).toContainText('Email or password is incorrect');
  });
});

test('E2E-09: an expired access token is refreshed silently', async ({ page }) => {
  let failedOnce = false;
  await page.route('**/api/v1/accounts**', async (route) => {
    if (!failedOnce) {
      failedOnce = true;
      await route.fulfill({
        status: 401,
        contentType: 'application/problem+json',
        body: JSON.stringify({ title: 'Token expired', status: 401, code: 'TOKEN_EXPIRED' }),
      });
      return;
    }
    await route.continue();
  });
  await page.goto('/overview');
  await expect(page.getByTestId('kpi-card-cost')).toBeVisible();
  expect(failedOnce).toBe(true);
});

test('E2E-10: logging out protects the app again', async ({ page }) => {
  await page.goto('/overview');
  await page.getByTestId('user-menu').click();
  await page.getByTestId('logout').click();
  await expect(page).toHaveURL(/\/login/);
  await page.goto('/overview');
  await expect(page).toHaveURL(/\/login/);
});

test.describe('as meera', () => {
  test.use({ loginAs: 'meera' });

  test("E2E-11: another account's alert link shows not found", async ({ page, playwright }) => {
    const arjun = await playwright.request.newContext({ baseURL: test.info().project.use.baseURL });
    const login = await arjun.post('/api/v1/auth/login', {
      data: { email: 'arjun@example.com', password: DEMO_PASSWORD },
    });
    const token = (await login.json()).access_token as string;
    const alerts = await (await arjun.get('/api/v1/alerts', { headers: { Authorization: `Bearer ${token}` } })).json();
    const foreignId = alerts.items[0].id as string;
    await arjun.dispose();

    await page.goto(`/alerts/${foreignId}`);
    await expect(page.getByTestId('not-found')).toBeVisible();
  });
});
```

### 5.4 Additional tests you must write

- Backend: `Secure` is on the cookie when `ANOMETRICS_ENV=cloud`; tampered token → 401 `UNAUTHENTICATED`; `require_admin` → 403 for non-admins.
- Frontend unit: interceptor retries exactly once; guard redirects with `next`; login page validation.

## 6. Verify script — create exactly

`scripts/verify/pr-17.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-17 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests (earlier locked tests must still pass)" make test
step "PR-17 locked backend tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr17_auth.py -q"
step "API client regenerated" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "seed E2E users" make seed-e2e
step "E2E: whole suite (now logged in)" bash -c "cd frontend && E2E_SKIP_SEED=1 npm run e2e"

code="$(curl -s -o /dev/null -w '%{http_code}' "$API_BASE/accounts")"
expect_eq "anonymous /accounts is 401" "$code" "401"
token="$(curl -fsS -X POST "$API_BASE/auth/login" -H 'Content-Type: application/json' \
  -d '{"email":"meera@example.com","password":"demo-password-123"}' | jq -r .access_token)"
[ -n "$token" ] && [ "$token" != "null" ] && pass "demo login works" || fail "demo login failed"
names="$(curl -fsS "$API_BASE/accounts" -H "Authorization: Bearer $token" | jq -r '[.items[].name] | join(",")')"
expect_eq "meera sees only her account" "$names" "Décor Store"

echo "All PR-17 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-17.sh` | All PASS |
| 2 | Log in as meera; DevTools → Application → Cookies | `am_refresh` is HttpOnly, SameSite Strict, path `/api/v1/auth`; nothing in localStorage |
| 3 | Reload the page while logged in | Still logged in (silent refresh) |
| 4 | Six wrong passwords | Lockout message |

## 8. PR description (paste)

> **PR-17 — Authentication and scope.** argon2id passwords, JWT access tokens, rotating refresh cookie with reuse detection, lockout, `/me`, scope on every data route (404 outside scope), users CLI, login UI with silent refresh, logout, not-found page; test clients log in automatically. Linked: AN-060–AN-064; closes AC-01.1–AC-01.4, AC-02.1–AC-02.3, AC-03.1–AC-03.3. Tested: `bash scripts/verify/pr-17.sh` all PASS. Locked test changes: none (support files replaced as instructed).
