"""PR-12 extra tests: date, campaign, muted and severity filters, created-at sort, masking."""

from __future__ import annotations

import pytest

from tests.helpers.mini import quick_seed

pytestmark = pytest.mark.integration


@pytest.fixture
def seeded(tmp_path, cli, api):
    quick_seed(cli, tmp_path)
    return api


def _items(api, **params):
    body = api.get("/alerts", params=params).json()
    return body["items"]


def _all(api):
    return _items(api, page_size=100)


def test_from_and_to_filter_on_metric_date(seeded):
    everything = _all(seeded)
    dates = sorted({i["metric_date"] for i in everything})
    assert len(dates) >= 2
    only_first = _items(seeded, **{"from": dates[0], "to": dates[0], "page_size": 100})
    assert only_first and {i["metric_date"] for i in only_first} == {dates[0]}
    later = _items(seeded, **{"from": dates[1], "page_size": 100})
    assert later and all(i["metric_date"] >= dates[1] for i in later)
    earlier = _items(seeded, **{"to": dates[0], "page_size": 100})
    assert earlier and all(i["metric_date"] <= dates[0] for i in earlier)
    assert _items(seeded, **{"from": "2030-01-01"}) == []


def test_campaign_filter(seeded):
    everything = _all(seeded)
    campaign_id = everything[0]["campaign"]["id"]
    items = _items(seeded, campaign_id=campaign_id, page_size=100)
    assert items and all(i["campaign"]["id"] == campaign_id for i in items)
    assert len(items) <= len(everything)


def test_muted_filter(seeded, sql):
    target = _all(seeded)[0]["id"]
    sql("UPDATE alerts SET is_muted = true WHERE id = :id", id=target)
    muted = _items(seeded, muted="true", page_size=100)
    assert {i["id"] for i in muted} == {target} and all(i["is_muted"] for i in muted)
    unmuted = _items(seeded, muted="false", page_size=100)
    assert unmuted and target not in {i["id"] for i in unmuted}


def test_sort_by_created_at_newest_first(seeded, sql):
    ids = [i["id"] for i in _all(seeded)]
    assert len(ids) >= 3
    # Spread the creation times so the order is unambiguous: the last listed becomes the newest.
    for offset, alert_id in enumerate(ids):
        sql(
            "UPDATE alerts SET created_at = now() + make_interval(mins => :m) WHERE id = :id",
            m=offset,
            id=alert_id,
        )
    items = _items(seeded, sort="-created_at", page_size=100)
    stamps = [i["created_at"] for i in items]
    assert stamps == sorted(stamps, reverse=True)
    assert [i["id"] for i in items] == list(reversed(ids))


def test_repeated_severity_values_are_combined(seeded):
    both = _items(seeded, severity=["critical", "warning"], page_size=100)
    assert both and {i["severity"] for i in both} <= {"critical", "warning"}
    critical = _items(seeded, severity="critical", page_size=100)
    warning = _items(seeded, severity="warning", page_size=100)
    assert {i["id"] for i in both} == {i["id"] for i in critical} | {i["id"] for i in warning}


def test_status_filter_can_ask_for_retracted(seeded, sql):
    victim = _all(seeded)[0]["id"]
    sql("UPDATE alerts SET status = 'retracted' WHERE id = :id", id=victim)
    assert victim not in {i["id"] for i in _all(seeded)}
    retracted = _items(seeded, status="retracted", page_size=100)
    assert [i["id"] for i in retracted] == [victim]


def test_bad_filter_values_are_422(seeded):
    assert seeded.get("/alerts", params={"severity": "urgent"}).status_code == 422
    assert seeded.get("/alerts", params={"status": "gone"}).status_code == 422
    assert seeded.get("/alerts", params={"metric": "revenue"}).status_code == 422
    assert seeded.get("/alerts", params={"sort": "headline"}).status_code == 422
    assert seeded.get("/alerts", params={"account_id": "nope"}).status_code == 422


def test_email_recipients_are_masked_in_detail(seeded, sql):
    alert = _all(seeded)[0]
    sql(
        "INSERT INTO notifications (alert_id, channel, recipient, alert_severity, status, "
        "attempts, sent_at) VALUES (:a, 'email', 'meera@example.com', :sev, 'sent', 1, now())",
        a=alert["id"],
        sev=alert["severity"],
    )
    body = seeded.get(f"/alerts/{alert['id']}").json()
    assert [n["recipient"] for n in body["notifications"]] == ["m***@example.com"]
    note = body["notifications"][0]
    assert note["channel"] == "email" and note["status"] == "sent" and note["sent_at"]
    assert "meera" not in str(body)


def test_detail_lists_active_before_retracted_anomalies(seeded, sql):
    alert = next(i for i in _all(seeded) if i["anomaly_count"] >= 1)
    sql(
        "UPDATE anomalies SET status = 'retracted' WHERE id = ("
        "SELECT id FROM anomalies WHERE alert_id = :a ORDER BY metric LIMIT 1)",
        a=alert["id"],
    )
    anomalies = seeded.get(f"/alerts/{alert['id']}").json()["anomalies"]
    statuses = [a["status"] for a in anomalies]
    assert statuses == sorted(statuses)  # "active" sorts before "retracted"
    assert "retracted" in statuses
    assert seeded.get(f"/alerts/{alert['id']}").json()["anomaly_count"] == statuses.count("active")


def test_alert_outside_scope_is_404(seeded, sql):
    from anometrics.api.deps import get_scope

    alert_id = _all(seeded)[0]["id"]
    seeded.client.app.dependency_overrides[get_scope] = lambda: []
    try:
        assert seeded.get(f"/alerts/{alert_id}").status_code == 404
        assert seeded.get("/alerts").json()["total"] == 0
    finally:
        seeded.client.app.dependency_overrides.pop(get_scope, None)


def test_mask_email():
    from anometrics.services.alerts import mask_email

    assert mask_email("meera@example.com") == "m***@example.com"
    assert mask_email("x@y.org") == "x***@y.org"
    assert mask_email("not-an-email") == "***"


def test_detail_sorts_anomalies_by_status_severity_then_metric_order(seeded, sql):
    """Issue #18: active first, critical → warning → info, then cost, conversions, clicks, ..."""
    alert = next(i for i in _all(seeded) if i["anomaly_count"] >= 1)
    source = sql("SELECT id FROM anomalies WHERE alert_id = :a LIMIT 1", a=alert["id"])[0]["id"]
    # Keep only that one anomaly on the alert so every variant below has a free metric slot.
    sql("DELETE FROM anomalies WHERE alert_id = :a AND id <> :src", a=alert["id"], src=source)
    # The seeded row becomes the last one expected (retracted, info), freeing its metric.
    sql(
        "UPDATE anomalies SET metric = 'cvr', severity = 'info', status = 'retracted' "
        "WHERE id = :src",
        src=source,
    )
    variants = [  # inserted in a scrambled order on purpose
        ("clicks", "critical", "active"),
        ("conversions", "info", "active"),
        ("ctr", "critical", "retracted"),
        ("impressions", "critical", "active"),
        ("cpa", "warning", "active"),
        ("cost", "critical", "active"),
    ]
    for metric, severity, status in variants:
        sql(
            "INSERT INTO anomalies (campaign_id, metric_date, metric, direction, rule, method, "
            "  observed, baseline, spread, spread_effective, z_score, ratio, threshold, "
            "  window_start, window_end, baseline_days, severity, status, alert_id) "
            "SELECT campaign_id, metric_date, :m, direction, rule, method, observed, baseline, "
            "  spread, spread_effective, z_score, ratio, threshold, window_start, window_end, "
            "  baseline_days, :s, :st, alert_id FROM anomalies WHERE id = :src",
            m=metric,
            s=severity,
            st=status,
            src=source,
        )

    anomalies = seeded.get(f"/alerts/{alert['id']}").json()["anomalies"]
    assert [(a["metric"], a["severity"], a["status"]) for a in anomalies] == [
        ("cost", "critical", "active"),
        ("clicks", "critical", "active"),
        ("impressions", "critical", "active"),
        ("cpa", "warning", "active"),
        ("conversions", "info", "active"),
        ("ctr", "critical", "retracted"),
        ("cvr", "info", "retracted"),
    ]
