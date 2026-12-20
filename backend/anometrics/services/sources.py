"""Building the source adapter for a pipeline run (CLI and admin API share this)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from sqlalchemy import Engine

from anometrics.core.errors import AnometricsError
from anometrics.core.logging import get_logger
from anometrics.sources.base import SourceAdapter
from anometrics.sources.csv_dataset import CsvDatasetSource
from anometrics.sources.manifest import ManifestError

_log = get_logger(__name__)


def build_source(
    source: str, manifest: Path | None, as_of: date | None, engine: Engine
) -> tuple[SourceAdapter, str | None]:
    """The adapter for `source` and the dataset id to record on its accounts (datasets only)."""
    if source == "google_ads":
        from anometrics.services.google_ads import build_source as build_google_ads

        return build_google_ads(engine), None
    assert manifest is not None
    try:
        dataset = CsvDatasetSource(manifest, as_of=as_of)
    except ManifestError as exc:
        # The run record and the page get one short line; the full detail goes to the log.
        _log.error("dataset manifest not usable", manifest=str(manifest), detail=str(exc))
        raise AnometricsError(_manifest_summary(manifest, exc), "MANIFEST_INVALID") from exc
    except (OSError, ValueError, KeyError) as exc:
        _log.error("dataset could not be read", manifest=str(manifest), detail=repr(exc))
        raise AnometricsError(
            f"cannot read the data of {manifest} ({_reason(exc)})", "SOURCE_UNAVAILABLE"
        ) from exc
    return dataset, dataset.manifest.dataset_id


def _reason(exc: BaseException) -> str:
    if isinstance(exc, FileNotFoundError):
        return "file not found"
    if isinstance(exc, PermissionError):
        return "permission denied"
    return type(exc).__name__


def _manifest_summary(manifest: Path, exc: ManifestError) -> str:
    """`cannot read X (file not found)`, or the first problem with a count of the others."""
    first = exc.issues[0]
    if "No such file" in first.message:
        return f"cannot read {manifest} (file not found)"
    if "Permission denied" in first.message:
        return f"cannot read {manifest} (permission denied)"
    more = len(exc.issues) - 1
    extra = f" (+{more} more)" if more else ""
    return f"{manifest} is invalid: {first.message}{extra}"
