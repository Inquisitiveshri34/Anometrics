"""Demo seeding: replay a dataset day by day so the database looks like months of real use."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import Engine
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
) -> DemoSummary:
    """Run the pipeline for every `as_of` from `date_range.start + 1` to `until` (inclusive).

    `until` defaults to `date_range.end + 1 day`, so the last data day is scored too.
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
        if result.status != "succeeded":
            raise AnometricsError(
                f"pipeline for {as_of} finished {result.status}; seeding stopped", "SEED_FAILED"
            )
        days += 1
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


def seed_e2e_fixture(engine: Engine, password: str) -> None:
    """Create the E2E users and their account links. Safe to run again."""
    with Session(engine) as session:
        for email, (is_admin, external_ids) in E2E_USERS.items():
            auth_service.upsert_user(session, email, password, is_admin=is_admin)
            session.flush()
            auth_service.link_user_to_accounts(session, email, list(external_ids))
        session.commit()
