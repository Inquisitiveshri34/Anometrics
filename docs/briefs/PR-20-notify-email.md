# PR-20 — Alert templates, email delivery and golden tests

| Field | Value |
| --- | --- |
| Milestone | M5 Product completeness (exit) |
| Branch | `notify/email` |
| Backlog | AN-069 (closes OD2), AN-070, AN-071 |
| Stories / requirements | US-15, US-16, US-24; FR-10, FR-19; NFR-05 |
| Depends on | PR-18, PR-19 |
| Size | L |

## 1. Goal

Every alert reads exactly as specified in `docs/detection/alert-message-spec.md`, in-app and by email; emails go to the configured recipients with retries; failures are visible; nothing is sent twice.

## 2. Context

Read the whole alert message spec. Minimal headlines exist (PR-10). Settings include channels and recipients (PR-19). **Decide OD2 (email provider)** and record it; locally Mailpit receives SMTP mail.

## 3. Files

**Add**

| File | Responsibility |
| --- | --- |
| `backend/anometrics/alerts/templates/context.py` | `AnomalyView`, `Links`, `RenderContext`, `RenderedAlert` — **exact, §4** |
| `backend/anometrics/alerts/templates/phrases.py` | Metric labels, window words (`zscore` → "14-day average"; `mad` → "usual level over the last 14 days", using `baseline_days`), multiple-vs-percentage rule (spec §4.1) |
| `backend/anometrics/alerts/templates/hints.py` | "What to check" library (spec §7, exact sentences) |
| `backend/anometrics/alerts/templates/details.py` | Details line (spec §3) |
| `backend/anometrics/alerts/templates/subjects.py` | Email subjects (spec §8.1), campaign truncated to 60 characters with "…" |
| `backend/anometrics/alerts/templates/render.py` | `render_alert(ctx) -> RenderedAlert` |
| `backend/anometrics/alerts/templates/email.txt.j2`, `email.html.j2` | Layouts (spec §8.1): single column, ≤ 600 px, severity as text + icon, `lang="en"`, Jinja2 autoescape on |
| `backend/anometrics/alerts/mailer.py` | `Mailer` protocol `send(to: str, subject: str, text: str, html: str) -> None`; `SmtpMailer`; `MemoryMailer` (module-level `memory_outbox() -> list[dict]`, `clear_memory_outbox()`), `FailingMailer` (always raises); `get_mailer(settings)` by `MAIL_BACKEND`; retry 3 attempts with delays `base, 2·base, 4·base` seconds (`MAIL_RETRY_BASE_SECONDS`) |
| `backend/tests/golden/alerts/*.txt` | Golden renderings (one per metric × direction, zero-conversion, grouped, persistent, update) created by your golden test with `--update-golden` once, then reviewed by hand |
| `backend/tests/acceptance/test_pr20_templates.py` | **Locked, §5.1** |
| `backend/tests/acceptance/test_pr20_email.py` | **Locked, §5.2** |
| `backend/tests/unit/alerts/test_golden.py` | Your golden-file test (§5.4) |
| `frontend/e2e/tests/email.spec.ts` | **Locked, §5.3** |
| `scripts/verify/pr-20.sh` | **Exact, §6** |

**Modify**

| File | Change |
| --- | --- |
| `backend/anometrics/alerts/templates/headlines.py` | Becomes a thin wrapper over `render_alert` |
| `backend/anometrics/jobs/detect.py` | Store `headline` and `what_to_check` from `render_alert` on every alert create/update |
| `backend/anometrics/jobs/notify.py` | Email notifications: if `email_enabled` and alert severity ≥ `email_min_severity`, one `notifications` row per recipient (`channel='email'`, `recipient` = address); unique key prevents duplicates; status `sent` or `failed` with `attempts` and `last_error`; "Update: " subject when severity increased; retracted alerts send no email |
| `backend/anometrics/core/config.py` | `mail_backend`, `mail_host`, `mail_port`, `mail_from`, `mail_username`, `mail_password`, `mail_use_tls`, `mail_retry_base_seconds` |
| `backend/anometrics/demo.py` | `--fixture e2e`: recipients ACC1 → `meera@example.com`, ACC2 → `arjun@example.com` (set before replaying) |
| `backend/pyproject.toml` | `jinja2` |
| `frontend/src/app/features/alerts/alert-detail-page.html` | Real what-to-check text; delivery status per channel (`data-testid="delivery-status"`, shows "Email not delivered" for failed) |
| `frontend/e2e/global-setup.ts` | Before seeding, clear Mailpit: `fetch('http://localhost:8025/api/v1/messages', { method: 'DELETE' })` (ignore errors) |
| `docker-compose.yml` | `api` env `MAIL_BACKEND=smtp`, `MAIL_HOST=mailpit`, `MAIL_PORT=1025`, `MAIL_FROM=alerts@anometrics.local`, `APP_BASE_URL=http://localhost:4200` |
| `.env.example` | Mail variables |
| `docs/planning/decision-log.md` | **Close OD2** |
| `docs/detection/alert-message-spec.md` | Link the golden folder; record any wording changes |
| `CHANGELOG.md` | Unreleased: "Plain-language alert templates and email delivery" |

## 4. Template interfaces (exact)

```python
@dataclass(frozen=True)
class AnomalyView:
    metric: str               # cost | clicks | impressions | ctr | cpc | conversions | cvr | cpa
    direction: str            # spike | drop
    rule: str                 # zscore | mad | zero_conversion
    method: str               # zscore | mad
    observed: float
    baseline: float
    spread_effective: float
    z_score: float
    ratio: float | None
    threshold: float
    window_start: date
    window_end: date
    baseline_days: int
    severity: str             # info | warning | critical
    clicks_on_day: float | None = None   # needed by the zero-conversion headline

@dataclass(frozen=True)
class Links:
    alert_url: str
    campaign_url: str
    mute_url: str
    settings_url: str

@dataclass(frozen=True)
class RenderContext:
    account_name: str
    currency_code: str
    campaign_name: str
    metric_date: date
    anomalies: tuple[AnomalyView, ...]
    links: Links
    persistent_days: int = 0      # >= 2 adds " This has continued for N days."
    update: bool = False          # severity increased -> "Update: " subject prefix

@dataclass(frozen=True)
class RenderedAlert:
    severity: str
    headline: str
    what_to_check: str
    other_lines: tuple[str, ...]
    details: str
    email_subject: str
    email_text: str
    email_html: str

def render_alert(ctx: RenderContext) -> RenderedAlert: ...
```

Headline anomaly = highest severity, ties broken by cost > conversions > clicks > cpa > cpc > cvr > ctr > impressions. `other_lines` = one sentence per other anomaly, same order.

## 5. Tests

### 5.1 Locked template tests — create exactly, never edit

`backend/tests/acceptance/test_pr20_templates.py`

```python
"""PR-20 acceptance tests: exact alert wording from docs/detection/alert-message-spec.md."""
from __future__ import annotations

from datetime import date

import pytest

from anometrics.alerts.templates.context import AnomalyView, Links, RenderContext
from anometrics.alerts.templates.render import render_alert

DAY = date(2026, 12, 16)
LINKS = Links(alert_url="http://localhost:4200/alerts/abc", campaign_url="http://localhost:4200/campaigns/c1",
              mute_url="http://localhost:4200/campaigns/c1?mute=1", settings_url="http://localhost:4200/settings")


def view(metric="cost", direction="spike", observed=12_400.0, baseline=3_880.0, severity="critical",
         rule="zscore", method="zscore", z=20.3, spread=420.0, clicks_on_day=None):
    ratio = observed / baseline if baseline else None
    return AnomalyView(metric=metric, direction=direction, rule=rule, method=method, observed=observed,
                       baseline=baseline, spread_effective=spread, z_score=z, ratio=ratio, threshold=3.0,
                       window_start=date(2026, 12, 2), window_end=date(2026, 12, 15), baseline_days=14,
                       severity=severity, clicks_on_day=clicks_on_day)


def ctx(*anomalies, campaign="Campaign X", **kwargs):
    return RenderContext(account_name="Décor Store", currency_code="INR", campaign_name=campaign,
                         metric_date=DAY, anomalies=tuple(anomalies), links=LINKS, **kwargs)


def test_spend_spike_headline_and_subject():
    r = render_alert(ctx(view()))
    assert r.headline == "Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026."
    assert r.email_subject == "[Critical] Campaign X: spend 3.2× normal"
    assert r.severity == "critical"
    assert "z-score" not in r.headline
    assert r.what_to_check == ("Check recent budget or bid changes, new keywords or audiences, "
                               "and whether the campaign's daily budget was edited.")


def test_spend_drop():
    r = render_alert(ctx(view(direction="drop", observed=420.0, z=-8.2)))
    assert r.headline == "Spend fell to ₹420 for Campaign X on 16 Dec 2026, 89% below the 14-day average (₹3,880)."
    assert r.email_subject == "[Critical] Campaign X: spend 89% below normal"


def test_small_increase_uses_percent():
    r = render_alert(ctx(view(observed=3_880.0 * 1.38, z=4.1, severity="warning")))
    assert r.headline.startswith("Spend is 38% above the 14-day average for Campaign X")


def test_mad_method_wording():
    r = render_alert(ctx(view(method="mad", rule="mad")))
    assert "3.2× the usual level over the last 14 days" in r.headline


def test_zero_conversion_headline():
    r = render_alert(ctx(view(metric="conversions", direction="drop", rule="zero_conversion", observed=0.0,
                              baseline=12.0, z=-9.0, spread=1.5, clicks_on_day=380.0)))
    assert r.headline == ("No conversions were recorded for Campaign X on 16 Dec 2026, although it got 380 clicks "
                          "(it usually gets about 12 conversions a day). This may be a tracking problem.")
    assert r.email_subject == "[Critical] Campaign X: no conversions recorded"


def test_cost_per_click_rise():
    r = render_alert(ctx(view(metric="cpc", observed=14.76, baseline=9.70, severity="warning", z=5.1, spread=0.9)))
    assert r.headline == ("Each click cost more than usual for Campaign X on 16 Dec 2026: "
                          "cost per click rose to ₹14.76 from a usual ₹9.70.")
    assert r.email_subject == "[Warning] Campaign X: cost per click up to ₹14.76"


def test_click_through_rate_drop():
    r = render_alert(ctx(view(metric="ctr", direction="drop", observed=0.012, baseline=0.034,
                              severity="warning", z=-4.4, spread=0.005)))
    assert r.headline == ("Fewer people clicked your ads for Campaign X on 16 Dec 2026: "
                          "click-through rate fell to 1.2% from a usual 3.4%.")


def test_clicks_spike():
    r = render_alert(ctx(view(metric="clicks", observed=840.0, baseline=400.0, severity="warning", z=5.0, spread=40.0)))
    assert r.headline == "Clicks are 2.1× the 14-day average for Campaign X (840 vs 400) on 16 Dec 2026."


def test_grouped_alert_uses_most_severe_headline_and_lists_others():
    r = render_alert(ctx(
        view(metric="clicks", observed=840.0, baseline=400.0, severity="warning", z=5.0, spread=40.0),
        view(),
        view(metric="cpc", observed=14.76, baseline=9.70, severity="warning", z=5.1, spread=0.9),
    ))
    assert r.headline.startswith("Spend is 3.2×")
    assert len(r.other_lines) == 2
    assert "2.1×" in r.other_lines[0] and "840 vs 400" in r.other_lines[0]
    assert "₹14.76" in r.other_lines[1]


def test_details_line():
    r = render_alert(ctx(view()))
    for part in ("14 days", "2–15 Dec 2026", "₹3,880", "₹420", "z-score 20.3", "alerts start at 3.0"):
        assert part in r.details, part


def test_persistent_change_suffix():
    r = render_alert(ctx(view(), persistent_days=3))
    assert r.headline.endswith("This has continued for 3 days.")


def test_update_subject_prefix():
    assert render_alert(ctx(view(), update=True)).email_subject == "Update: [Critical] Campaign X: spend 3.2× normal"


def test_info_alert_subject():
    r = render_alert(ctx(view(metric="conversions", observed=30.0, baseline=12.0, severity="info", z=6.5, spread=2.0)))
    assert r.severity == "info" and r.email_subject.startswith("[Info] ")


def test_long_campaign_names_are_truncated_in_subjects():
    name = "Search - " + "Very Long Campaign Name " * 4
    r = render_alert(ctx(view(), campaign=name))
    campaign_part = r.email_subject.removeprefix("[Critical] ").split(": spend")[0]
    assert len(campaign_part) <= 60 and campaign_part.endswith("…")
    assert name in r.email_text


def test_email_bodies_are_complete():
    r = render_alert(ctx(view()))
    for part in ("Décor Store", "Campaign X", r.headline, "What to check", LINKS.alert_url, "Details"):
        assert part in r.email_text, part
    assert 'lang="en"' in r.email_html and LINKS.alert_url in r.email_html


def test_html_escapes_campaign_names():
    r = render_alert(ctx(view(), campaign="<script>alert(1)</script>"))
    assert "&lt;script&gt;" in r.email_html
    assert "<script>alert(1)</script>" not in r.email_html


@pytest.mark.parametrize("metric", ["cost", "clicks", "impressions", "ctr", "cpc", "conversions", "cvr", "cpa"])
@pytest.mark.parametrize("direction", ["spike", "drop"])
def test_every_metric_and_direction_renders_completely(metric, direction):
    observed, baseline = (30.0, 10.0) if direction == "spike" else (2.0, 10.0)
    if metric in ("ctr", "cvr"):
        observed, baseline = observed / 1000, baseline / 1000
    r = render_alert(ctx(view(metric=metric, direction=direction, observed=observed, baseline=baseline,
                              severity="warning", z=5.0 if direction == "spike" else -5.0, spread=1.0)))
    assert "Campaign X" in r.headline and "16 Dec 2026" in r.headline
    assert r.what_to_check and r.details and r.email_subject
    assert len(r.headline) <= 200
```

### 5.2 Locked email delivery tests — create exactly, never edit

`backend/tests/acceptance/test_pr20_email.py`

```python
"""PR-20 acceptance tests: email notifications through the pipeline (memory and failing mailers)."""
from __future__ import annotations

import pytest

from tests.helpers.db import reset_app_caches
from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration


@pytest.fixture
def mailer(monkeypatch):
    def use(backend):
        monkeypatch.setenv("MAIL_BACKEND", backend)
        monkeypatch.setenv("MAIL_RETRY_BASE_SECONDS", "0")
        monkeypatch.setenv("APP_BASE_URL", "http://localhost:4200")
        reset_app_caches()
        from anometrics.alerts.mailer import clear_memory_outbox

        clear_memory_outbox()
    return use


def _prepare(tmp_path, cli, sql, *, email_enabled=True):
    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-02")
    sql("UPDATE detection_settings SET email_enabled = :on, email_recipients = ARRAY['meera@example.com'] "
        "WHERE account_id = (SELECT id FROM accounts WHERE external_id='ACC1')", on=email_enabled)
    return manifest


def test_critical_alert_is_emailed_once(tmp_path, cli, sql, mailer):
    mailer("memory")
    manifest = _prepare(tmp_path, cli, sql)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-26")
    from anometrics.alerts.mailer import memory_outbox

    spike = [m for m in memory_outbox() if m["subject"] == "[Critical] Campaign X: spend 3.5× normal"
             or m["subject"].startswith("[Critical] Campaign X: spend")]
    assert len(spike) == 1
    message = spike[0]
    assert message["to"] == "meera@example.com"
    assert "What to check" in message["text"] and "http://localhost:4200/alerts/" in message["text"]
    rows = sql("SELECT n.status, n.attempts FROM notifications n JOIN alerts a ON a.id = n.alert_id "
               "JOIN campaigns c ON c.id = a.campaign_id WHERE n.channel='email' "
               "AND c.external_id='C1' AND a.metric_date='2026-01-25'")
    assert rows == [{"status": "sent", "attempts": 1}]

    cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", "2026-01-26")
    assert len([m for m in memory_outbox() if m["subject"].startswith("[Critical] Campaign X: spend")]) == 1


def test_stored_headline_uses_the_templates(tmp_path, cli, sql, mailer):
    mailer("memory")
    manifest = _prepare(tmp_path, cli, sql)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-26")
    alert = sql("SELECT a.headline, a.what_to_check FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
                "WHERE c.external_id='C1' AND a.metric_date='2026-01-25'")[0]
    assert alert["headline"].startswith("Spend is ") and "the 14-day average for Campaign X" in alert["headline"]
    assert alert["what_to_check"].startswith("Check recent budget or bid changes")


def test_email_disabled_sends_nothing(tmp_path, cli, sql, mailer):
    mailer("memory")
    manifest = _prepare(tmp_path, cli, sql, email_enabled=False)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-26")
    from anometrics.alerts.mailer import memory_outbox

    assert memory_outbox() == []
    assert sql("SELECT count(*) AS n FROM notifications WHERE channel='email'")[0]["n"] == 0


def test_info_alerts_are_not_emailed(tmp_path, cli, sql, mailer):
    mailer("memory")
    manifest = _prepare(tmp_path, cli, sql)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-02-15")
    emailed = sql("SELECT DISTINCT a.severity FROM notifications n JOIN alerts a ON a.id = n.alert_id "
                  "WHERE n.channel='email'")
    assert {r["severity"] for r in emailed} <= {"warning", "critical"}


def test_failed_email_is_recorded_and_in_app_still_created(tmp_path, cli, sql, mailer):
    mailer("failing")
    manifest = _prepare(tmp_path, cli, sql)
    user = sql("INSERT INTO users (email, password_hash) VALUES ('meera@example.com', 'x') RETURNING id")[0]["id"]
    sql("INSERT INTO user_accounts (user_id, account_id) SELECT :u, id FROM accounts WHERE external_id='ACC1'", u=user)
    cli("demo", "seed", "--manifest", manifest, "--until", "2026-01-26", expect_exit=None)
    rows = sql("SELECT n.channel, n.status, n.attempts, n.last_error FROM notifications n JOIN alerts a ON a.id = n.alert_id "
               "JOIN campaigns c ON c.id = a.campaign_id WHERE c.external_id='C1' AND a.metric_date='2026-01-25'")
    email = [r for r in rows if r["channel"] == "email"]
    in_app = [r for r in rows if r["channel"] == "in_app"]
    assert email and email[0]["status"] == "failed" and email[0]["attempts"] == 3 and email[0]["last_error"]
    assert in_app and in_app[0]["status"] == "sent"
```

### 5.3 Locked E2E test — create exactly, never edit

`frontend/e2e/tests/email.spec.ts`

```ts
import { expect, test } from '../support/fixtures';

const MAILPIT = process.env['MAILPIT_BASE'] ?? 'http://localhost:8025';

test.use({ loginAs: 'meera' });

test('E2E-15: the alert email has the right subject and its link opens the alert', async ({ page, request }) => {
  const list = await (await request.get(`${MAILPIT}/api/v1/messages`)).json();
  const message = list.messages.find((m: { Subject: string }) => m.Subject.startsWith('[Critical] Campaign X: spend'));
  expect(message, 'no critical spend email for Campaign X in Mailpit').toBeTruthy();
  expect(message.To[0].Address).toBe('meera@example.com');

  const full = await (await request.get(`${MAILPIT}/api/v1/message/${message.ID}`)).json();
  const link = (full.Text as string).match(/http:\/\/localhost:4200\/alerts\/[0-9a-f-]{36}/)?.[0];
  expect(link).toBeTruthy();
  expect(full.Text).toContain('What to check');

  await page.goto(link!.replace('http://localhost:4200', ''));
  await expect(page.getByTestId('alert-headline')).toContainText('Campaign X');
  await expect(page.getByTestId('delivery-status')).toContainText(/Email/i);
});
```

### 5.4 Additional tests you must write

- `test_golden.py`: renders every case in `tests/golden/alerts/` and compares; `pytest --update-golden` rewrites them (add the option in `conftest.py`).
- Mailer unit tests: retry delays use the configured base; SMTP mailer builds a multipart message with text and HTML.

## 6. Verify script — create exactly

`scripts/verify/pr-20.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-20 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint (templates stay pure)" make lint
step "all unit + integration tests" make test
step "PR-20 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr20_templates.py tests/acceptance/test_pr20_email.py -q"
step "E2E: whole suite (seed sends fresh emails to Mailpit)" make e2e

subjects="$(curl -fsS http://localhost:8025/api/v1/messages | jq -r '.messages[].Subject')"
expect_contains "critical spend email in Mailpit" "$subjects" "[Critical] Campaign X: spend"
expect_contains "zero-conversion email in Mailpit" "$subjects" "no conversions recorded"
grep -qiE "OD2.*(closed|decided|accepted)" docs/planning/decision-log.md && pass "OD2 recorded" || fail "close OD2 in the decision log"

echo "All PR-20 checks passed."
```

## 7. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-20.sh` | All PASS |
| 2 | Open `http://localhost:8025`, read 3 emails on a narrow window | Headline first, readable without images, links work |
| 3 | `docker compose stop mailpit`, replay a new anomaly day, `docker compose start mailpit` | Alert detail shows "Email not delivered"; in-app notification exists |
| 4 | Ask someone non-technical to read 3 alerts | They can say what changed and what to check |

## 8. PR description (paste)

> **PR-20 — Templates and email.** Spec-exact headlines, hints, details and subjects; text + HTML emails; SMTP/memory/failing mailers with retries; email notifications per recipient with dedupe and update rule; stored alert text from templates; OD2 decided. Linked: AN-069–AN-071; closes AC-15.1–AC-15.4, AC-16.2, AC-24.1; NFR-05. Tested: `bash scripts/verify/pr-20.sh` all PASS. Locked test changes: none.
