"""Command-line interface (`anometrics ...`)."""

from __future__ import annotations

from pathlib import Path

import typer
from alembic import command
from alembic.config import Config

from anometrics import __version__

app = typer.Typer(no_args_is_help=True, help="Anometrics command-line tools.")


db_app = typer.Typer(no_args_is_help=True, help="Database migrations.")
app.add_typer(db_app, name="db")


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
