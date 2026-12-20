"""Golden renderings of every alert shape (alert-message-spec §10).

`pytest --update-golden tests/unit/alerts/test_golden.py` rewrites the files in
`tests/golden/alerts/`; review the diff by hand before committing.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from anometrics.alerts.templates.context import AnomalyView, Links, RenderContext
from anometrics.alerts.templates.render import render_alert

GOLDEN = Path(__file__).resolve().parents[2] / "golden" / "alerts"
DAY = date(2026, 12, 16)
LINKS = Links(
    alert_url="https://app.example/alerts/5d2b0c1e-0000-4000-8000-000000000001",
    campaign_url="https://app.example/campaigns/c9e0-0001?metric=cost",
    mute_url="https://app.example/campaigns/c9e0-0001?mute=1",
    settings_url="https://app.example/settings",
)
METRICS = ("cost", "clicks", "impressions", "ctr", "cpc", "conversions", "cvr", "cpa")
INFO_ONLY = {("ctr", "spike"), ("cpc", "drop"), ("conversions", "spike"), ("cvr", "spike"),
             ("cpa", "drop")}  # fmt: skip


def view(metric: str = "cost", direction: str = "spike", *, observed: float = 12_400.0,
         baseline: float = 3_880.0, severity: str = "critical", rule: str = "zscore",
         method: str = "zscore", z: float = 20.3, spread: float = 420.0,
         clicks: float | None = None) -> AnomalyView:  # fmt: skip
    return AnomalyView(
        metric=metric, direction=direction, rule=rule, method=method, observed=observed,
        baseline=baseline, spread_effective=spread, z_score=z,
        ratio=observed / baseline if baseline else None, threshold=3.0,
        window_start=date(2026, 12, 2), window_end=date(2026, 12, 15), baseline_days=14,
        severity=severity, clicks_on_day=clicks,
    )  # fmt: skip


def context(*anomalies: AnomalyView, **kwargs: object) -> RenderContext:
    return RenderContext(
        account_name="Décor Store", currency_code="INR", campaign_name="Campaign X",
        metric_date=DAY, anomalies=anomalies, links=LINKS, **kwargs,  # type: ignore[arg-type]
    )  # fmt: skip


def _metric_case(metric: str, direction: str) -> RenderContext:
    observed, baseline = (30.0, 10.0) if direction == "spike" else (2.0, 10.0)
    if metric in ("ctr", "cvr"):
        observed, baseline = observed / 1000, baseline / 1000
    severity = "info" if (metric, direction) in INFO_ONLY else "warning"
    z = 5.0 if direction == "spike" else -5.0
    return context(view(metric, direction, observed=observed, baseline=baseline,
                        severity=severity, z=z, spread=1.0))  # fmt: skip


def _cases() -> dict[str, RenderContext]:
    cases = {
        f"{metric}_{direction}": _metric_case(metric, direction)
        for metric in METRICS
        for direction in ("spike", "drop")
    }
    cases["cost_spike_critical"] = context(view())
    cases["cost_drop_critical"] = context(view(direction="drop", observed=420.0, z=-8.2))
    cases["cost_spike_mad"] = context(view(method="mad", rule="mad"))
    cases["zero_conversion"] = context(
        view("conversions", "drop", observed=0.0, baseline=12.0, rule="zero_conversion", z=-9.0,
             spread=1.5, clicks=380.0)
    )  # fmt: skip
    cases["grouped"] = context(
        view("clicks", observed=840.0, baseline=400.0, severity="warning", z=5.0, spread=40.0),
        view(),
        view("cpc", observed=14.76, baseline=9.70, severity="warning", z=5.1, spread=0.9),
    )  # fmt: skip
    cases["persistent"] = context(view(), persistent_days=3)
    cases["update"] = context(view(), update=True)
    return cases


CASES = _cases()


def _render(name: str) -> str:
    rendered = render_alert(CASES[name])
    return f"Subject: {rendered.email_subject}\n\n{rendered.email_text}"


def test_every_shape_has_a_golden_file(update_golden: bool) -> None:
    if update_golden:
        GOLDEN.mkdir(parents=True, exist_ok=True)
        for stale in GOLDEN.glob("*.txt"):
            if stale.stem not in CASES:
                stale.unlink()
    assert {p.stem for p in GOLDEN.glob("*.txt")} == set(CASES) or update_golden


@pytest.mark.parametrize("name", sorted(CASES))
def test_rendering_matches_golden(name: str, update_golden: bool) -> None:
    path = GOLDEN / f"{name}.txt"
    actual = _render(name)
    if update_golden:
        GOLDEN.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == actual
