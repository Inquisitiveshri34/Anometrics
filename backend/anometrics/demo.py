"""Demo seeding: replay a dataset day by day so the database looks like months of real use."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from anometrics.core.clock import Clock
from anometrics.core.errors import AnometricsError
from anometrics.jobs.pipeline import PipelineJob
from anometrics.repositories import alerts as alert_repo
from anometrics.repositories import anomalies as anomaly_repo
from anometrics.services import auth as auth_service
from anometrics.sources.csv_dataset import CsvDatasetSource
from anometrics.sources.manifest import load_manifest


@dataclass(frozen=True, slots=True)
class DemoSummary:
    days: int
    anomalies_created: int
    alerts_created: int
    anomalies_total: int
    alerts_total: int


def _data_is_current(manifest_path: Path) -> bool:
    """True when the data file exists and matches the checksum recorded in the manifest."""
    manifest = load_manifest(manifest_path, check_file=False)
    expected = manifest.raw.get("checksum_sha256")
    if not manifest.data_file.is_file() or not expected:
        return False
    return bool(hashlib.sha256(manifest.data_file.read_bytes()).hexdigest() == expected)


def _generate(manifest_path: Path) -> None:
    # Imported here: only seeding a synthetic dataset needs the generator.
    from anometrics.datagen.generator import generate, read_manifest
    from anometrics.datagen.writer import write_dataset

    write_dataset(generate(read_manifest(manifest_path)), manifest_path)


def seed_demo(
    manifest_path: Path,
    engine: Engine,
    *,
    until: date | None = None,
    clock: Clock | None = None,
    on_day: Callable[[date, str], None] | None = None,
    after_first_day: Callable[[], None] | None = None,
) -> DemoSummary:
    """Run the pipeline for every `as_of` from `date_range.start + 1` to `until` (inclusive).

    `until` defaults to `date_range.end + 1 day`, so the last data day is scored too.
    `after_first_day` runs once the first day has created the accounts: the E2E fixture links its
    users and sets the email recipients then, so they are in place before the first alert is
    notified.
    """
    if not _data_is_current(manifest_path):
        _generate(manifest_path)
    manifest = load_manifest(manifest_path)
    last = until or manifest.date_range_end + timedelta(days=1)

    days = anomalies = alerts = 0
    as_of = manifest.date_range_start + timedelta(days=1)
    while as_of <= last:
        source = CsvDatasetSource(manifest_path, as_of=as_of)
        result = PipelineJob(
            source, engine, clock=clock, trigger="manual", dataset_id=manifest.dataset_id
        ).run(as_of=as_of)
        if on_day is not None:
            on_day(as_of, result.status)
        if result.status == "failed":  # `partial` (for example a mail failure) carries on
            raise AnometricsError(
                f"pipeline for {as_of} finished {result.status}; seeding stopped", "SEED_FAILED"
            )
        days += 1
        if days == 1 and after_first_day is not None:
            after_first_day()
        anomalies += result.anomalies_created
        alerts += result.alerts_created
        as_of += timedelta(days=1)
    with Session(engine) as session:
        anomalies_total = anomaly_repo.count_all(session)
        alerts_total = alert_repo.count_all(session)
    return DemoSummary(days, anomalies, alerts, anomalies_total, alerts_total)


# email -> (is_admin, linked external account IDs). Used by the E2E suite and `make seed-e2e`.
E2E_USERS: dict[str, tuple[bool, tuple[str, ...]]] = {
    "meera@example.com": (False, ("ACC1",)),
    "arjun@example.com": (False, ("ACC2",)),
    "sana@example.com": (False, ("ACC1", "ACC2")),
    "admin@example.com": (True, ("ACC1", "ACC2")),
}


def reset_dataset(engine: Engine, manifest_path: Path) -> None:
    """Delete every row that belongs to the dataset's accounts, the accounts included.

    Users are kept (they are not tied to one dataset). Children go before parents, in one
    transaction, so a failure leaves the database as it was.
    """
    manifest = load_manifest(manifest_path, check_file=False)
    codes = [str(account["code"]) for account in manifest.accounts if "code" in account]
    with engine.begin() as conn:
        ids = [
            row[0]
            for row in conn.execute(
                text(
                    "SELECT id FROM accounts WHERE dataset_id = :dataset "
                    "OR (source = 'dataset' AND external_id = ANY(:codes))"
                ),
                {"dataset": manifest.dataset_id, "codes": codes},
            )
        ]
        if not ids:
            return
        params = {"ids": ids}
        campaigns = "SELECT id FROM campaigns WHERE account_id = ANY(:ids)"
        alerts = "SELECT id FROM alerts WHERE account_id = ANY(:ids)"
        for statement in (
            f"DELETE FROM notifications WHERE alert_id IN ({alerts})",
            f"DELETE FROM alert_events WHERE alert_id IN ({alerts})",
            f"DELETE FROM anomalies WHERE campaign_id IN ({campaigns})",
            "DELETE FROM alerts WHERE account_id = ANY(:ids)",
            f"DELETE FROM campaign_mutes WHERE campaign_id IN ({campaigns})",
            f"DELETE FROM daily_metrics WHERE campaign_id IN ({campaigns})",
            "DELETE FROM campaigns WHERE account_id = ANY(:ids)",
            "DELETE FROM settings_history WHERE account_id = ANY(:ids)",
            "DELETE FROM detection_settings WHERE account_id = ANY(:ids)",
            "DELETE FROM job_runs WHERE account_id = ANY(:ids) OR source = 'dataset'",
            "DELETE FROM accounts WHERE id = ANY(:ids)",  # user_accounts cascade
        ):
            conn.execute(text(statement), params)


def seed_e2e_users(engine: Engine, password: str) -> None:
    """Create the E2E users (no links yet). Safe to run again."""
    with Session(engine) as session:
        for email, (is_admin, _) in E2E_USERS.items():
            auth_service.upsert_user(session, email, password, is_admin=is_admin)
        session.commit()


def link_e2e_users(engine: Engine) -> None:
    """Link each E2E user to its accounts; the accounts must exist."""
    with Session(engine) as session:
        for email, (_, external_ids) in E2E_USERS.items():
            auth_service.link_user_to_accounts(session, email, list(external_ids))
        session.commit()


# Account external ID -> who receives its alert emails in the E2E fixture (PR-20).
E2E_RECIPIENTS: dict[str, str] = {"ACC1": "meera@example.com", "ACC2": "arjun@example.com"}


def set_e2e_recipients(engine: Engine) -> None:
    """Switch email alerts on for the demo accounts, with the E2E users as recipients."""
    with engine.begin() as conn:
        for external_id, address in E2E_RECIPIENTS.items():
            conn.execute(
                text(
                    "UPDATE detection_settings SET email_enabled = true, "
                    "  email_recipients = ARRAY[CAST(:address AS text)] "
                    "WHERE account_id IN (SELECT id FROM accounts "
                    "  WHERE source = 'dataset' AND external_id = :external_id)"
                ),
                {"address": address, "external_id": external_id},
            )


# The E2E fixture replays `synthetic_mini_e2e`: synthetic_mini plus 8 extra planted critical
# anomalies. At the real default threshold the plain demo data has only 5 open critical alerts,
# fewer than a suite run with `--repeat-each=3` consumes. The normal demo seed keeps synthetic_mini
# and the real defaults.

# Open critical alerts the E2E suite needs on one seed for `--repeat-each=3`.
# How it was worked out: one full pass of the suite on a fresh seed moved 2 critical alerts
# out of "open" (E2E-04 and E2E-12 each acknowledge one). Three repeats consume 3 x 2 = 6,
# and the last test still needs one open alert to click, so 6 + 1 = 7.
# If you add a spec that changes a critical alert, raise E2E_CRITICAL_ALERTS_PER_RUN.
E2E_CRITICAL_ALERTS_PER_RUN = 2
E2E_REPEATS = 3
E2E_MIN_OPEN_CRITICAL = E2E_CRITICAL_ALERTS_PER_RUN * E2E_REPEATS + 1


def check_e2e_critical_alerts(engine: Engine) -> int:
    """Fail loudly when the fixture has too few open critical alerts for the suite."""
    with engine.connect() as conn:
        open_critical = int(
            conn.execute(
                text("SELECT count(*) FROM alerts WHERE severity = 'critical' AND status = 'open'")
            ).scalar_one()
        )
    if open_critical < E2E_MIN_OPEN_CRITICAL:
        raise AnometricsError(
            f"E2E fixture has {open_critical} open critical alerts; the suite needs at least "
            f"{E2E_MIN_OPEN_CRITICAL} ({E2E_CRITICAL_ALERTS_PER_RUN} used per run x {E2E_REPEATS} "
            "repeats + 1 left open)",
            "E2E_FIXTURE_TOO_SMALL",
        )
    return open_critical


def seed_e2e_fixture(engine: Engine, password: str) -> None:
    """Create the E2E users and their account links. Safe to run again."""
    seed_e2e_users(engine, password)
    link_e2e_users(engine)


def seed_e2e(
    manifest_path: Path,
    engine: Engine,
    password: str,
    *,
    until: date | None = None,
    on_day: Callable[[date, str], None] | None = None,
) -> DemoSummary:
    """Full reset, then replay: every E2E run starts from the same state."""
    if not _data_is_current(manifest_path):
        _generate(manifest_path)
    reset_dataset(engine, manifest_path)
    seed_e2e_users(engine, password)

    def after_first_day() -> None:
        link_e2e_users(engine)
        set_e2e_recipients(engine)

    summary = seed_demo(
        manifest_path,
        engine,
        until=until,
        on_day=on_day,
        after_first_day=after_first_day,
    )
    if until is None:  # a shortened replay (tests) is not the suite's data
        check_e2e_critical_alerts(engine)
    return summary
