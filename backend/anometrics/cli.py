"""Command-line interface (`anometrics ...`)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Annotated

import typer
from alembic import command
from alembic.config import Config

from anometrics import __version__
from anometrics.sources.csv_dataset import CsvDatasetSource
from anometrics.sources.manifest import extra_columns, validate_manifest

app = typer.Typer(no_args_is_help=True, help="Anometrics command-line tools.")


db_app = typer.Typer(no_args_is_help=True, help="Database migrations.")
app.add_typer(db_app, name="db")


data_app = typer.Typer(no_args_is_help=True, help="Dataset tools.")
app.add_typer(data_app, name="data")


@app.callback()
def main() -> None:
    """Anometrics command-line tools."""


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
) -> None:
    """Validate MANIFEST and its data file; exit 1 and list every issue if invalid."""
    issues = validate_manifest(manifest)
    if issues:
        for issue in issues:
            typer.echo(f"{issue.code} {issue.path}: {issue.message}")
        raise typer.Exit(code=1)
    source = CsvDatasetSource(manifest)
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
