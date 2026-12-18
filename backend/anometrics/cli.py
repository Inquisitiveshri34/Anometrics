"""Command-line interface (`anometrics ...`)."""

from __future__ import annotations

import typer

from anometrics import __version__

app = typer.Typer(no_args_is_help=True, help="Anometrics command-line tools.")


@app.callback()
def main() -> None:
    """Anometrics command-line tools."""


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(f"anometrics {__version__}")
