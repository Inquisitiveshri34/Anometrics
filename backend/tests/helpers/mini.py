"""Prepare an isolated copy of data/manifests/synthetic_mini.yaml in a temporary folder."""
from __future__ import annotations

import shutil
from pathlib import Path

from typer.testing import CliRunner

from tests.helpers.db import REPO_ROOT

MINI_SOURCE = REPO_ROOT / "data" / "manifests" / "synthetic_mini.yaml"


def prepare_mini(tmp_path: Path) -> Path:
    """Copy the mini manifest to <tmp>/manifests/, generate its CSV into <tmp>/raw/, return the manifest path."""
    from anometrics.cli import app

    target_dir = tmp_path / "manifests"
    target_dir.mkdir(parents=True, exist_ok=True)
    manifest = target_dir / MINI_SOURCE.name
    shutil.copy(MINI_SOURCE, manifest)
    result = CliRunner().invoke(app, ["data", "generate", str(manifest)])
    assert result.exit_code == 0, result.output
    return manifest
