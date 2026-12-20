"""Building the source adapter for a pipeline run (CLI and admin API share this)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from sqlalchemy import Engine

from anometrics.sources.base import SourceAdapter
from anometrics.sources.csv_dataset import CsvDatasetSource


def build_source(
    source: str, manifest: Path | None, as_of: date | None, engine: Engine
) -> tuple[SourceAdapter, str | None]:
    """The adapter for `source` and the dataset id to record on its accounts (datasets only)."""
    if source == "google_ads":
        from anometrics.services.google_ads import build_source as build_google_ads

        return build_google_ads(engine), None
    assert manifest is not None
    dataset = CsvDatasetSource(manifest, as_of=as_of)
    return dataset, dataset.manifest.dataset_id
