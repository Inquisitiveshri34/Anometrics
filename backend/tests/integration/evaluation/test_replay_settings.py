"""The replay really runs with the grid point's settings, in a temporary database (PR-25)."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from anometrics.db.session import get_engine
from anometrics.evaluation.grid import GridPoint
from anometrics.evaluation.replay import evaluate_dataset
from tests.helpers.mini import prepare_mini

pytestmark = pytest.mark.integration


def test_replay_uses_point_settings_and_drops_the_temporary_database(tmp_path, db):
    manifest = prepare_mini(tmp_path)
    seen: list[tuple[str, str, str | None, str]] = []

    def hook(engine, point):
        with engine.connect() as conn:
            methods = {r[0] for r in conn.execute(text("SELECT DISTINCT method FROM anomalies"))}
            stored = conn.execute(
                text("SELECT DISTINCT method, window_days FROM detection_settings")
            ).all()
            name = conn.execute(text("SELECT current_database()")).scalar_one()
        seen.append((point.method, ",".join(sorted(methods)), str(stored), name))

    points = [GridPoint("mad", 7, 2.5, 5)]
    evaluate_dataset(manifest, points, main_engine=get_engine(), on_point_done=hook)

    assert len(seen) == 1
    method, anomaly_methods, stored, name = seen[0]
    assert anomaly_methods == "mad"
    assert "('mad', 7)" in stored
    assert name.startswith("anometrics_eval_")
    with db.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM pg_database WHERE datname = :n"), {"n": name}
            ).scalar_one()
            == 0
        )
        assert conn.execute(text("SELECT count(*) FROM anomalies")).scalar_one() == 0
