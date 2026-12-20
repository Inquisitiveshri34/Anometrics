"""Migration 0007 (D24): new default 3.5, untouched accounts move, chosen thresholds stay."""

from __future__ import annotations

import pytest
from alembic import command
from sqlalchemy import create_engine, text

from tests.helpers.db import alembic_config

pytestmark = pytest.mark.integration


def _account(conn, name):
    return conn.execute(
        text(
            "INSERT INTO accounts (source, external_id, name, currency_code, time_zone) "
            "VALUES ('dataset', :n, :n, 'INR', 'Asia/Kolkata') RETURNING id"
        ),
        {"n": name},
    ).scalar_one()


def test_round_trip_moves_only_untouched_accounts(db, migrated_db_url):
    cfg = alembic_config(migrated_db_url)
    command.downgrade(cfg, "20270301_0006_job_type_retention")
    engine = create_engine(migrated_db_url)
    try:
        with engine.begin() as conn:
            untouched, chosen = _account(conn, "U"), _account(conn, "K")
            for acc in (untouched, chosen):
                conn.execute(
                    text("INSERT INTO detection_settings (account_id) VALUES (:a)"), {"a": acc}
                )
            assert (
                conn.execute(
                    text("SELECT threshold FROM detection_settings WHERE account_id = :a"),
                    {"a": untouched},
                ).scalar_one()
                == 3.0
            )
            # the user set 3.0 explicitly through the settings page: history says so
            conn.execute(
                text(
                    "INSERT INTO settings_history "
                    "(account_id, field, old_value, new_value, changed_at) "
                    "VALUES (:a, 'threshold', '3.5'::jsonb, '3.0'::jsonb, now())"
                ),
                {"a": chosen},
            )
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            rows = {
                r[0]: float(r[1])
                for r in conn.execute(text("SELECT account_id, threshold FROM detection_settings"))
            }
            assert rows[untouched] == 3.5 and rows[chosen] == 3.0
            new = _account(conn, "N")
            conn.execute(
                text("INSERT INTO detection_settings (account_id) VALUES (:a)"), {"a": new}
            )
            assert (
                float(
                    conn.execute(
                        text("SELECT threshold FROM detection_settings WHERE account_id = :a"),
                        {"a": new},
                    ).scalar_one()
                )
                == 3.5
            )
    finally:
        engine.dispose()
        command.upgrade(cfg, "head")
