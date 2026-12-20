"""Replay a dataset day by day per grid point, in a temporary database dropped afterwards."""

from __future__ import annotations

import csv
import logging
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import structlog
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from anometrics.core.config import get_settings
from anometrics.evaluation.grid import GridPoint
from anometrics.evaluation.matching import keep_ratio_as_evidence_only, match
from anometrics.evaluation.metrics import summarise
from anometrics.evaluation.types import Detection, Label, MatchResult, Metrics
from anometrics.jobs.detect import DetectJob
from anometrics.jobs.ingest import IngestJob
from anometrics.sources.csv_dataset import CsvDatasetSource
from anometrics.sources.manifest import Manifest, load_manifest

MIN_HISTORY_DAYS = 7
DAYS_PER_MONTH = 30.0
BACKEND_DIR = Path(__file__).resolve().parents[2]


@dataclass
class PointResult:
    point: GridPoint
    result: MatchResult
    metrics: Metrics


@dataclass
class DatasetEvaluation:
    manifest: Manifest
    labels: list[Label]
    campaign_months: float
    points: list[PointResult]


def load_labels(manifest: Manifest) -> list[Label]:
    if manifest.labels_file is None:
        return []
    with manifest.labels_file.open(newline="", encoding="utf-8") as handle:
        return [
            Label(
                row["anomaly_id"],
                row["account"],
                row["campaign"],
                row["metric"],
                row["type"],
                date.fromisoformat(row["start_date"]),
                date.fromisoformat(row["end_date"]),
                row["expected_severity"] or None,
            )
            for row in csv.DictReader(handle)
        ]


def _admin_engine() -> Engine:
    url = make_url(get_settings().database_url).set(database="postgres")
    return create_engine(url, isolation_level="AUTOCOMMIT")


@contextmanager
def temporary_database() -> Iterator[Engine]:
    """A fresh, migrated database that exists only for the `with` block."""
    main_url = make_url(get_settings().database_url)
    name = f"anometrics_eval_{uuid.uuid4().hex[:12]}"
    admin = _admin_engine()
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = main_url.set(database=name)
    engine = create_engine(url, pool_pre_ping=True)
    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(Path(__file__).parents[1] / "db" / "migrations"))
        cfg.set_main_option(
            "sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%")
        )
        command.upgrade(cfg, "head")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _truncate(engine: Engine) -> None:
    with engine.begin() as conn:
        tables = (
            conn.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
                )
            )
            .scalars()
            .all()
        )
        if tables:
            quoted = ", ".join(f'"{t}"' for t in tables)
            conn.execute(text(f"TRUNCATE {quoted} RESTART IDENTITY CASCADE"))  # noqa: S608


def _apply_settings(engine: Engine, point: GridPoint) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO detection_settings (account_id) SELECT id FROM accounts "
                "ON CONFLICT DO NOTHING"
            )
        )
        conn.execute(
            text(
                "UPDATE detection_settings SET method = :m, window_days = :w, threshold = :t, "
                "zero_conv_min_baseline = :z"
            ),
            {
                "m": point.method,
                "w": point.window_days,
                "t": point.threshold,
                "z": point.zero_conv_min_baseline,
            },
        )


_ACTIVE = (
    "SELECT n.id, a.external_id AS account, c.external_id AS campaign, n.metric, n.rule, "
    "n.metric_date, n.severity FROM anomalies n "
    "JOIN campaigns c ON c.id = n.campaign_id JOIN accounts a ON a.id = c.account_id "
    "WHERE n.status = 'active'"
)


def _replay_point(
    engine: Engine,
    point: GridPoint,
    sources: dict[date, CsvDatasetSource],
    days: list[date],
    dataset_id: str,
) -> list[Detection]:
    first_seen: dict[uuid.UUID, Detection] = {}
    for run_date in days:
        source = sources[run_date]
        IngestJob(source, engine, trigger="manual", dataset_id=dataset_id).run(as_of=run_date)
        _apply_settings(engine, point)
        DetectJob(engine, trigger="manual").run(as_of=run_date)
        with engine.connect() as conn:
            for row in conn.execute(text(_ACTIVE)).mappings():
                first_seen.setdefault(
                    row["id"],
                    Detection(
                        row["account"],
                        row["campaign"],
                        row["metric"],
                        row["rule"],
                        row["metric_date"],
                        run_date,
                        row["severity"],
                    ),
                )
    with engine.connect() as conn:
        still_active = {row["id"] for row in conn.execute(text(_ACTIVE)).mappings()}
    return [d for anomaly_id, d in first_seen.items() if anomaly_id in still_active]


def user_marked_false_positives(engine: Engine) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                text("SELECT count(*) FROM alerts WHERE status = 'false_positive'")
            ).scalar_one()
        )


def evaluate_dataset(
    manifest_path: Path,
    points: list[GridPoint],
    *,
    main_engine: Engine,
    on_point_done: Callable[[Engine, GridPoint], None] | None = None,
) -> DatasetEvaluation:
    """Replay the dataset for every grid point. The main database is only read (false positives)."""
    manifest = load_manifest(Path(manifest_path), today=None)
    labels = load_labels(manifest)
    first_run = manifest.date_range_start + timedelta(days=MIN_HISTORY_DAYS)
    last_run = manifest.date_range_end + timedelta(days=1)
    days = [first_run + timedelta(days=i) for i in range((last_run - first_run).days + 1)]
    sources = {day: CsvDatasetSource(manifest_path, as_of=day) for day in days}
    campaigns = sum(
        len(sources[days[-1]].list_campaigns(account))
        for account in sources[days[-1]].list_accounts()
    )
    campaign_months = campaigns * len(days) / DAYS_PER_MONTH
    user_fp = user_marked_false_positives(main_engine)

    results: list[PointResult] = []
    # 36 points x ~100 days of job logs would drown the output: silence them for the replay.
    previous = structlog.get_config()
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL))
    try:
        with temporary_database() as engine:
            for point in points:
                _truncate(engine)
                detections = _replay_point(engine, point, sources, days, manifest.dataset_id)
                if on_point_done is not None:
                    on_point_done(engine, point)
                if point.evidence_only_ratio:
                    detections = keep_ratio_as_evidence_only(detections)
                matched = match(detections, labels)
                results.append(
                    PointResult(
                        point,
                        matched,
                        summarise(
                            matched,
                            labels,
                            campaign_months=campaign_months,
                            user_false_positives=user_fp,
                        ),
                    )
                )
    finally:
        structlog.configure(**previous)
    return DatasetEvaluation(manifest, labels, campaign_months, results)
