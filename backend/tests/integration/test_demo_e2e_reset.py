"""`demo seed --fixture e2e` rebuilds the dataset's data from scratch on every run (PR-18)."""

from __future__ import annotations

import pytest

from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration

COUNTS = (
    "SELECT (SELECT count(*) FROM alerts) AS alerts, (SELECT count(*) FROM notifications) AS n, "
    "(SELECT count(*) FROM accounts) AS accounts, (SELECT count(*) FROM user_accounts) AS links"
)


def test_e2e_seed_is_a_full_reset(tmp_path, cli, sql):
    manifest = prepare_mini(tmp_path)
    args = ("demo", "seed", "--manifest", manifest, "--until", "2026-02-15", "--fixture", "e2e")
    cli(*args)
    first = sql(COUNTS)[0]
    assert first["links"] == 6 and first["n"] > 0

    # Dirty the state the way the E2E suite does: acknowledge, mute and read.
    sql("UPDATE alerts SET status = 'acknowledged', status_note = 'x'")
    sql(
        "INSERT INTO campaign_mutes (campaign_id, starts_at, ends_at) "
        "SELECT id, now() - interval '1 hour', now() + interval '1 day' FROM campaigns"
    )
    sql("UPDATE notifications SET read_at = now()")

    cli(*args)
    assert sql(COUNTS)[0] == first
    assert sql("SELECT count(*) AS n FROM campaign_mutes")[0]["n"] == 0
    assert sql("SELECT count(*) AS n FROM alerts WHERE status <> 'open'")[0]["n"] == 0
    assert sql("SELECT count(*) AS n FROM notifications WHERE read_at IS NOT NULL")[0]["n"] == 0
    assert sql("SELECT count(*) AS n FROM users")[0]["n"] == 4
