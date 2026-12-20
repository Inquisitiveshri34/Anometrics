"""Command-line interface (`anometrics ...`)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

import typer
from alembic import command
from alembic.config import Config

from anometrics import __version__
from anometrics.core.config import get_settings
from anometrics.core.errors import AnometricsError
from anometrics.core.logging import get_logger
from anometrics.sources.base import SourceAdapter
from anometrics.sources.csv_dataset import CsvDatasetSource
from anometrics.sources.manifest import extra_columns, validate_manifest

app = typer.Typer(no_args_is_help=True, help="Anometrics command-line tools.")


db_app = typer.Typer(no_args_is_help=True, help="Database migrations.")
app.add_typer(db_app, name="db")


data_app = typer.Typer(no_args_is_help=True, help="Dataset tools.")
app.add_typer(data_app, name="data")


demo_app = typer.Typer(no_args_is_help=True, help="Demo data.")
app.add_typer(demo_app, name="demo")


users_app = typer.Typer(no_args_is_help=True, help="Users and their account links.")
app.add_typer(users_app, name="users")


accounts_app = typer.Typer(no_args_is_help=True, help="Accounts to monitor.")
app.add_typer(accounts_app, name="accounts")


retention_app = typer.Typer(no_args_is_help=True, help="Data retention.")
app.add_typer(retention_app, name="retention")


@app.callback()
def main() -> None:
    """Anometrics command-line tools."""
    # JSON log lines go to standard output, one per line, for every command.
    from anometrics.core.logging import clear_context, configure_logging

    configure_logging(get_settings())
    clear_context()


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(f"anometrics {__version__}")


def _alembic_config() -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "db" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", "")
    return cfg


@db_app.command("upgrade")
def db_upgrade() -> None:
    """Apply all migrations (upgrade to head)."""
    command.upgrade(_alembic_config(), "head")
    typer.echo("database is at head")


@db_app.command("downgrade")
def db_downgrade(revision: str = typer.Argument(..., help="Target revision, e.g. base.")) -> None:
    """Downgrade to REVISION."""
    command.downgrade(_alembic_config(), revision)
    typer.echo(f"database downgraded to {revision}")


@data_app.command("validate")
def data_validate(
    manifest: Annotated[Path, typer.Argument(help="Path to the dataset manifest (YAML).")],
    today: Annotated[
        str | None, typer.Option("--today", help="Day a rolling manifest is resolved for.")
    ] = None,
) -> None:
    """Validate MANIFEST and its data file; exit 1 and list every issue if invalid."""
    today_date = _parse_date("--today", today)
    issues = validate_manifest(manifest, today=today_date)
    if issues:
        for issue in issues:
            typer.echo(f"{issue.code} {issue.path}: {issue.message}")
        raise typer.Exit(code=1)
    source = CsvDatasetSource(manifest, as_of=today_date)
    accounts = source.list_accounts()
    campaigns = sum(len(source.list_campaigns(account)) for account in accounts)
    rows = sum(
        1 for account in accounts for _ in source.fetch_daily_metrics(account, date.min, date.max)
    )
    typer.echo(
        f"OK: {source.manifest.dataset_id} "
        f"({len(accounts)} accounts, {campaigns} campaigns, {rows} rows)"
    )
    extras = extra_columns(source.manifest)
    if extras:
        typer.echo(f"WARNING: CSV columns ignored (not in column_map): {', '.join(extras)}")


@data_app.command("generate")
def data_generate(
    manifest: Annotated[Path, typer.Argument(help="Path to a synthetic dataset manifest (YAML).")],
    today: Annotated[
        str | None,
        typer.Option("--today", help="Day a rolling manifest ends before (default: today)."),
    ] = None,
) -> None:
    """Generate the CSV and labels of a synthetic MANIFEST and write its checksum back."""
    from anometrics.datagen.generator import generate, read_manifest
    from anometrics.datagen.writer import write_dataset

    today_date = _parse_date("--today", today)
    try:
        dataset = generate(read_manifest(manifest), today=today_date)
        result = write_dataset(dataset, manifest)
    except AnometricsError as exc:
        typer.echo(f"{exc.code}: {exc.message}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"dataset:   {dataset.dataset_id}")
    typer.echo(f"rows:      {result.rows}")
    typer.echo(f"anomalies: {result.anomalies}")
    typer.echo(f"checksum:  {result.checksum}")


def _parse_date(option: str, value: str | None) -> date | None:
    if value is None:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise typer.BadParameter(f"{value!r} is not a YYYY-MM-DD date", param_hint=option) from exc


def _build_source(
    source: str, manifest: Path | None, as_of: date | None
) -> tuple[SourceAdapter, str | None]:
    """The adapter for `--source` and the dataset id to record on its accounts (datasets only)."""
    from anometrics.db.session import get_engine
    from anometrics.services.sources import build_source

    return build_source(source, manifest, as_of, get_engine())


def _build_source_or_record(
    job_type: str, source: str, manifest: Path | None, as_of: date | None, *, trigger: str
) -> tuple[SourceAdapter, str | None]:
    """Build the source; when that fails, leave a failed run behind so the banner shows it."""
    from anometrics.db.session import get_engine
    from anometrics.jobs.pipeline import record_failed_run

    try:
        return _build_source(source, manifest, as_of)
    except AnometricsError as exc:
        record_failed_run(
            get_engine(),
            job_type=job_type,
            source=source,
            trigger=trigger,
            error_code=exc.code,
            error_message=exc.message,
        )
        raise


@app.command()
def ingest(
    source: Annotated[str, typer.Option("--source", help="dataset or google_ads.")],
    manifest: Annotated[
        Path | None, typer.Option("--manifest", help="Dataset manifest (YAML).")
    ] = None,
    account: Annotated[
        str | None, typer.Option("--account", help="Only this external account ID.")
    ] = None,
    as_of: Annotated[
        str | None, typer.Option("--as-of", help="Pretend today is this date (YYYY-MM-DD).")
    ] = None,
    date_from: Annotated[
        str | None, typer.Option("--from", help="First date to fetch (needs --to).")
    ] = None,
    date_to: Annotated[
        str | None, typer.Option("--to", help="Last date to fetch (needs --from).")
    ] = None,
) -> None:
    """Load daily metrics from a source into the database (idempotent)."""
    # Imported here so `anometrics version` and friends stay fast and database-free.
    from anometrics.db.session import get_engine
    from anometrics.jobs.ingest import IngestJob

    if source not in ("dataset", "google_ads"):
        raise typer.BadParameter("must be 'dataset' or 'google_ads'", param_hint="--source")
    if source == "dataset" and manifest is None:
        raise typer.BadParameter("--manifest is required with --source dataset")
    if (date_from is None) != (date_to is None):
        raise typer.BadParameter("--from and --to must be given together")
    as_of_date = _parse_date("--as-of", as_of)
    start = _parse_date("--from", date_from)
    end = _parse_date("--to", date_to)

    try:
        adapter, dataset_id = _build_source_or_record(
            "ingest", source, manifest, as_of_date, trigger="manual"
        )
        job = IngestJob(adapter, get_engine(), trigger="manual", dataset_id=dataset_id)
        result = job.run(
            as_of=as_of_date, date_from=start, date_to=end, account_external_id=account
        )
    except AnometricsError as exc:
        typer.echo(f"{exc.code}: {exc.message}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"{'account':<16}{'range':<25}{'read':>8}{'upserted':>10}{'filled':>8}  status")
    for row in result.summaries:
        span = f"{row.range_start}..{row.range_end}" if row.range_start else "-"
        note = f" ({row.error_code})" if row.error_code else ""
        typer.echo(
            f"{row.account:<16}{span:<25}{row.rows_read:>8}{row.rows_upserted:>10}"
            f"{row.rows_filled:>8}  {row.status}{note}"
        )
    typer.echo(f"run {result.run_id}: {result.status}")
    if result.status != "succeeded":
        raise typer.Exit(code=1)


@app.command("detect")
def detect_command(
    as_of: Annotated[
        str | None, typer.Option("--as-of", help="Pretend today is this date (YYYY-MM-DD).")
    ] = None,
    account: Annotated[
        str | None, typer.Option("--account", help="Only this external account ID.")
    ] = None,
) -> None:
    """Score every campaign, store anomalies and group them into alerts (idempotent)."""
    from anometrics.db.session import get_engine
    from anometrics.jobs.detect import DetectJob

    as_of_date = _parse_date("--as-of", as_of)
    try:
        result = DetectJob(get_engine(), trigger="manual").run(
            as_of=as_of_date, account_external_id=account
        )
    except AnometricsError as exc:
        typer.echo(f"{exc.code}: {exc.message}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"{'account':<16}{'anomalies':>10}{'retracted':>10}{'alerts':>8}  status")
    for row in result.summaries:
        note = f" ({row.error_code})" if row.error_code else ""
        typer.echo(
            f"{row.account:<16}{row.anomalies_created:>10}{row.anomalies_retracted:>10}"
            f"{row.alerts_created:>8}  {row.status}{note}"
        )
    for row in result.summaries:
        if row.status == "skipped_locked":
            typer.echo("Another detect run is in progress for this account")
    typer.echo(f"detect: {result.status}")
    if result.status != "succeeded":
        raise typer.Exit(code=1)


@app.command("backfill")
def backfill_command(
    account: Annotated[str, typer.Option("--account", help="External account ID.")],
    date_from: Annotated[str, typer.Option("--from", help="First date (YYYY-MM-DD).")],
    date_to: Annotated[str, typer.Option("--to", help="Last date (YYYY-MM-DD).")],
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Run in a transaction that is rolled back.")
    ] = False,
    notify: Annotated[
        bool, typer.Option("--notify", help="Send notifications for the alerts it creates.")
    ] = False,
) -> None:
    """Re-ingest a date range and re-score every day in order, without duplicates."""
    from anometrics.jobs.backfill import backfill

    start = _parse_date("--from", date_from)
    end = _parse_date("--to", date_to)
    assert start is not None and end is not None
    try:
        result = backfill(account, start, end, dry_run=dry_run, notify=notify)
    except AnometricsError as exc:
        typer.echo(f"{exc.code}: {exc.message}", err=True)
        raise typer.Exit(code=1) from exc

    if result.dry_run:
        typer.echo("DRY RUN — no changes saved")
    typer.echo(f"account {result.account}: {result.start} to {result.end} ({result.days} days)")
    would = "would " if result.dry_run else ""
    if result.ingest_skipped:
        typer.echo("ingest: skipped (dataset account, stored rows are re-scored as they are)")
    typer.echo(f"rows that {would}change: {result.rows_changed}")
    typer.echo(f"anomalies that {would}be created: {result.anomalies_created}")
    typer.echo(f"anomalies that {would}be retracted: {result.anomalies_retracted}")
    typer.echo(f"alerts that {would}be created: {result.alerts_created}")
    if result.dry_run and notify:
        typer.echo("notifications: none are sent in a dry run")
    elif notify:
        typer.echo(f"notifications sent: {result.notifications_sent}")
    if result.run_id is not None:
        typer.echo(f"run {result.run_id}: {result.status}")
    if result.status != "succeeded":
        raise typer.Exit(code=1)


def _has_google_ads_accounts() -> bool:
    from anometrics.db.session import get_engine
    from anometrics.services.google_ads import has_active_accounts

    return has_active_accounts(get_engine())


@app.command("evaluate")
def evaluate_command(
    manifest: Annotated[Path, typer.Option("--manifest", help="Dataset manifest (YAML).")],
    grid: Annotated[
        str, typer.Option("--grid", help="default (36 points) or quick (defaults).")
    ] = "default",
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Output folder (default docs/evaluation/results/<id>)."),
    ] = None,
) -> None:
    """Replay a labelled dataset for a grid of settings and write precision/recall results."""
    from anometrics.db.session import get_engine
    from anometrics.evaluation.grid import build_grid
    from anometrics.evaluation.replay import evaluate_dataset
    from anometrics.evaluation.report import append_experiment_log, git_commit, write_report
    from anometrics.sources.manifest import ManifestError, load_manifest

    if grid not in ("default", "quick", "variants"):
        raise typer.BadParameter("must be 'default', 'quick' or 'variants'", param_hint="--grid")
    repo = Path(__file__).resolve().parents[2]
    try:
        dataset_id = load_manifest(manifest).dataset_id
        sub = Path("variants") if grid == "variants" else Path()
        target = out or repo / "docs" / "evaluation" / "results" / dataset_id / sub
        evaluation = evaluate_dataset(manifest, build_grid(grid), main_engine=get_engine())
    except (AnometricsError, ManifestError) as exc:
        typer.echo(f"{getattr(exc, 'code', 'MANIFEST_INVALID')}: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    write_report(evaluation, target, repo=repo, grid=grid)
    if out is None:
        append_experiment_log(
            repo / "docs" / "evaluation" / "experiment-log.md",
            evaluation,
            grid=grid,
            out=target.relative_to(repo),
            commit=git_commit(repo),
        )
    typer.echo(f"evaluated {dataset_id}: {len(evaluation.points)} grid point(s) -> {target}")


@app.command("pipeline")
def pipeline_command(
    source: Annotated[str, typer.Option("--source", help="dataset, google_ads or all.")],
    manifest: Annotated[
        Path | None, typer.Option("--manifest", help="Dataset manifest (YAML).")
    ] = None,
    as_of: Annotated[
        str | None, typer.Option("--as-of", help="Pretend today is this date (YYYY-MM-DD).")
    ] = None,
) -> None:
    """Run ingest, detect and notify as one pipeline."""
    from anometrics.db.session import get_engine
    from anometrics.jobs.pipeline import PipelineJob

    if source not in ("dataset", "google_ads", "all"):
        raise typer.BadParameter("must be 'dataset', 'google_ads' or 'all'", param_hint="--source")
    if source == "dataset" and manifest is None:
        raise typer.BadParameter("--manifest is required with --source dataset")
    as_of_date = _parse_date("--as-of", as_of)

    # `all` runs the dataset pipeline (when a manifest is given) and then the Google Ads one.
    kinds = ["dataset", "google_ads"] if source == "all" else [source]
    if source == "all" and manifest is None:
        kinds = ["google_ads"]
    ok = True
    for kind in kinds:
        if kind == "google_ads" and source == "all" and not _has_google_ads_accounts():
            # Nothing to read (and maybe no credentials either): not a failure, not retried.
            get_logger(__name__).info("pipeline: skipping google_ads, no active accounts")
            continue
        try:
            adapter, dataset_id = _build_source_or_record(
                "pipeline", kind, manifest, as_of_date, trigger="manual"
            )
            result = PipelineJob(
                adapter, get_engine(), trigger="manual", dataset_id=dataset_id
            ).run(as_of=as_of_date)
        except AnometricsError as exc:
            typer.echo(f"{exc.code}: {exc.message}", err=True)
            raise typer.Exit(code=1) from exc
        typer.echo(
            f"{kind + ': ' if source == 'all' else ''}"
            f"anomalies: {result.anomalies_created}  alerts: {result.alerts_created}  "
            f"notifications: {result.notify.notifications_sent if result.notify else 0}"
        )
        typer.echo(f"run {result.run_id}: {result.status}")
        ok = ok and result.status == "succeeded"
    if not ok:
        raise typer.Exit(code=1)


@retention_app.command("run")
def retention_run(
    as_of: Annotated[
        str | None, typer.Option("--as-of", help="Reference day (YYYY-MM-DD; default: today).")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Count what would be deleted, then roll back.")
    ] = False,
) -> None:
    """Delete data older than its retention window, relative to --as-of."""
    from anometrics.db.session import get_engine
    from anometrics.jobs.retention import run_retention

    as_of_date = _parse_date("--as-of", as_of) or datetime.now(UTC).date()
    try:
        result = run_retention(as_of_date, get_engine(), dry_run=dry_run)
    except AnometricsError as exc:
        typer.echo(f"{exc.code}: {exc.message}", err=True)
        raise typer.Exit(code=1) from exc
    if dry_run:
        typer.echo("DRY RUN — nothing was deleted")
    verb = "would be deleted" if dry_run else "deleted"
    for table, count in result.deleted.items():
        typer.echo(f"{table:<16}{count:>8} {verb}")
    if result.run_id is not None:
        typer.echo(f"run {result.run_id}: {result.status}")


@demo_app.command("seed")
def demo_seed(
    manifest: Annotated[Path, typer.Option("--manifest", help="Dataset manifest (YAML).")],
    until: Annotated[
        str | None, typer.Option("--until", help="Last as-of date (default: data end + 1 day).")
    ] = None,
    fixture: Annotated[
        str | None, typer.Option("--fixture", help="Extra fixtures to load (only 'e2e').")
    ] = None,
) -> None:
    """Replay MANIFEST day by day through the pipeline so the dashboard has history."""
    from anometrics.db.session import get_engine
    from anometrics.demo import seed_demo

    if fixture not in (None, "e2e"):
        raise typer.BadParameter("must be 'e2e'", param_hint="--fixture")
    until_date = _parse_date("--until", until)
    try:
        if fixture == "e2e":
            from anometrics.demo import seed_e2e

            summary = seed_e2e(
                manifest,
                get_engine(),
                get_settings().demo_password,
                until=until_date,
                on_day=lambda day, status: typer.echo(f"{day}: {status}"),
            )
            typer.echo("e2e fixture: users meera, arjun, sana, admin")
        else:
            summary = seed_demo(
                manifest,
                get_engine(),
                until=until_date,
                on_day=lambda day, status: typer.echo(f"{day}: {status}"),
            )
    except AnometricsError as exc:
        typer.echo(f"{exc.code}: {exc.message}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"days replayed: {summary.days}")
    typer.echo(f"anomalies: new {summary.anomalies_created}, total {summary.anomalies_total}")
    typer.echo(f"alerts: new {summary.alerts_created}, total {summary.alerts_total}")


@users_app.command("add")
def users_add(
    email: Annotated[str, typer.Argument(help="Email address (the login name).")],
    password: Annotated[
        str,
        typer.Option(
            "--password",
            prompt=True,
            hide_input=True,
            confirmation_prompt=True,
            help="Password (prompted for when omitted).",
        ),
    ],
    admin: Annotated[bool, typer.Option("--admin", help="Make the user an administrator.")] = False,
) -> None:
    """Create a user. Exit 1 when the email is already registered."""
    from sqlalchemy.orm import Session

    from anometrics.db.session import get_engine
    from anometrics.services import auth as auth_service

    with Session(get_engine()) as session:
        user = auth_service.add_user(session, email, password, is_admin=admin)
    if user is None:
        typer.echo(f"A user with email {email} already exists.", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"created user {user.email}{' (admin)' if user.is_admin else ''}")


@users_app.command("link")
def users_link(
    email: Annotated[str, typer.Argument(help="Email address of an existing user.")],
    account: Annotated[
        list[str],
        typer.Option("--account", help="External account ID to link (repeatable)."),
    ],
) -> None:
    """Link a user to one or more accounts, so they can see them."""
    from sqlalchemy.orm import Session

    from anometrics.db.session import get_engine
    from anometrics.services import auth as auth_service

    try:
        with Session(get_engine()) as session:
            auth_service.link_user_to_accounts(session, email, account)
    except AnometricsError as exc:
        typer.echo(f"{exc.code}: {exc.message}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"linked {email} to {', '.join(account)}")


@accounts_app.command("add")
def accounts_add(
    google_ads: Annotated[
        str,
        typer.Option(
            "--google-ads", help="Google Ads customer ID (10 digits) of a client account."
        ),
    ],
) -> None:
    """Add a Google Ads account: reads its name, currency and time zone from the API."""
    from anometrics.db.session import get_engine
    from anometrics.services.google_ads import add_account

    try:
        info = add_account(get_engine(), google_ads)
    except AnometricsError as exc:
        typer.echo(f"{exc.code}: {exc.message}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"added {info.external_id}: {info.name} ({info.currency_code}, {info.time_zone})")
