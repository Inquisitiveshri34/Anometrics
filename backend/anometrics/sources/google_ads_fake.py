"""Scripted stand-in for `GoogleAdsService`, so the adapter is testable offline.

Driven by a JSON script (see `docs/data/google-ads-integration.md` §11). The objects it returns
mimic the library: `row.customer.*`, `row.campaign.*`, `row.segments.date`, `row.metrics.*`;
`search_stream` yields batches with `.results`; `search` returns an iterable over all pages.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from anometrics.core.errors import AnometricsError

MID_STREAM = "UNAVAILABLE_MID_STREAM"
_BETWEEN = re.compile(r"BETWEEN '(\d{4}-\d{2}-\d{2})' AND '(\d{4}-\d{2}-\d{2})'")


class FakeGoogleAdsError(Exception):
    """Stands in for `GoogleAdsException`; `kind` is the error family or gRPC status name."""

    def __init__(self, kind: str, retry_delay: float | None = None) -> None:
        super().__init__(f"fake Google Ads error: {kind}")
        self.kind = kind
        self.retry_delay = retry_delay
        self.request_id = "fake-request-id"


def _enum(name: str) -> SimpleNamespace:
    return SimpleNamespace(name=name)


class _Pager:
    """Mimics the library's `search` pager: iterating it walks every page."""

    def __init__(self, rows: list[Any], page_size: int, *, fail_after_first_page: bool = False):
        size = max(page_size, 1)
        self.pages = [
            SimpleNamespace(results=rows[i : i + size]) for i in range(0, len(rows), size)
        ]
        self._fail = fail_after_first_page

    def __iter__(self) -> Iterator[Any]:
        for page in self.pages:
            yield from page.results
            if self._fail:
                raise FakeGoogleAdsError("UNAVAILABLE")


class FakeGoogleAdsService:
    def __init__(self, script: dict[str, Any]) -> None:
        self._customers: dict[str, Any] = script.get("customers", {})
        self._campaigns: dict[str, Any] = script.get("campaigns", {})
        self._metrics: dict[str, Any] = script.get("metrics", {})
        self._errors: dict[str, dict[str, list[str]]] = {
            customer: {method: list(kinds) for method, kinds in methods.items()}
            for customer, methods in script.get("errors", {}).items()
        }
        self._page_size = int(script.get("page_size", 10_000))
        self._batch_size = int(script.get("batch_size", 10_000))

    @classmethod
    def from_file(cls, path: str | Path) -> FakeGoogleAdsService:
        try:
            return cls(json.loads(Path(path).read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise AnometricsError(
                f"cannot read the Google Ads fake script {str(path)!r}", "SOURCE_ERROR"
            ) from exc

    # -- the two service methods the adapter uses ------------------------------------------------

    def search(self, customer_id: str, query: str) -> _Pager:
        kind = self._next_error(customer_id, "search")
        if kind is not None and kind != MID_STREAM:
            raise FakeGoogleAdsError(kind)
        return _Pager(
            self._rows(customer_id, query),
            self._page_size,
            fail_after_first_page=kind == MID_STREAM,
        )

    def search_stream(self, customer_id: str, query: str) -> Iterator[Any]:
        kind = self._next_error(customer_id, "search_stream")
        rows = self._rows(customer_id, query)
        return self._stream(rows, kind)

    # -- internals -------------------------------------------------------------------------------

    def _stream(self, rows: list[Any], kind: str | None) -> Iterator[Any]:
        if kind is not None and kind != MID_STREAM:
            raise FakeGoogleAdsError(kind)  # surfaces on first iteration, like the real stream
        size = max(self._batch_size, 1)
        for i in range(0, max(len(rows), 1), size):
            yield SimpleNamespace(results=rows[i : i + size])
            if kind == MID_STREAM:
                raise FakeGoogleAdsError("UNAVAILABLE")

    def _next_error(self, customer_id: str, method: str) -> str | None:
        queue = self._errors.get(customer_id, {}).get(method, [])
        return queue.pop(0) if queue else None

    def _rows(self, customer_id: str, query: str) -> list[Any]:
        if "FROM customer" in query:
            return self._customer_rows(customer_id)
        if "segments.date" in query:
            return self._metric_rows(customer_id, query)
        return self._campaign_rows(customer_id)

    def _customer_rows(self, customer_id: str) -> list[Any]:
        info = self._customers.get(customer_id)
        if info is None:
            raise FakeGoogleAdsError("AUTHORIZATION_ERROR")
        return [
            SimpleNamespace(
                customer=SimpleNamespace(
                    id=int(customer_id),
                    descriptive_name=info["descriptive_name"],
                    currency_code=info["currency_code"],
                    time_zone=info["time_zone"],
                    test_account=bool(info.get("test_account", False)),
                    manager=bool(info.get("manager", False)),
                )
            )
        ]

    def _campaign_rows(self, customer_id: str) -> list[Any]:
        return [
            SimpleNamespace(
                campaign=SimpleNamespace(
                    id=int(c["id"]),
                    name=c["name"],
                    status=_enum(c["status"]),
                    advertising_channel_type=_enum(c.get("advertising_channel_type", "UNKNOWN")),
                )
            )
            for c in self._campaigns.get(customer_id, [])
            if c["status"] != "REMOVED"
        ]

    def _metric_rows(self, customer_id: str, query: str) -> list[Any]:
        match = _BETWEEN.search(query)
        if match is None:
            raise FakeGoogleAdsError("QUERY_ERROR")
        start, end = date.fromisoformat(match[1]), date.fromisoformat(match[2])
        removed = {
            int(c["id"]) for c in self._campaigns.get(customer_id, []) if c["status"] == "REMOVED"
        }
        return [
            SimpleNamespace(
                campaign=SimpleNamespace(id=int(m["campaign_id"])),
                segments=SimpleNamespace(date=m["date"]),
                metrics=SimpleNamespace(
                    impressions=m["impressions"],
                    clicks=m["clicks"],
                    cost_micros=m["cost_micros"],
                    conversions=m["conversions"],
                    conversions_value=m["conversions_value"],
                ),
            )
            for m in self._metrics.get(customer_id, [])
            if start <= date.fromisoformat(m["date"]) <= end
            and int(m["campaign_id"]) not in removed
        ]
