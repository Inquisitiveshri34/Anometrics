"""What to do about a Google Ads failure: retry, stop the account, or stop the whole run."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from anometrics.core.errors import SourceError


@dataclass(frozen=True)
class Decision:
    action: Literal["retry", "stop_account", "stop_run"]
    code: str | None = None


class AccountStopped(SourceError):  # noqa: N818 - name reads better than AccountStoppedError
    """The source gave up on one account; the run continues with the next one."""


class RunStopped(SourceError):  # noqa: N818
    """The source cannot work for any account (e.g. unsupported API version)."""


_RETRY = Decision("retry")
_DECISIONS: dict[str, Decision] = {
    "RESOURCE_TEMPORARILY_EXHAUSTED": _RETRY,
    "UNAVAILABLE": _RETRY,
    "DEADLINE_EXCEEDED": _RETRY,
    "INTERNAL": _RETRY,
    "RESOURCE_EXHAUSTED": Decision("stop_account", "QUOTA_EXHAUSTED"),
    "AUTHENTICATION_ERROR": Decision("stop_account", "AUTH_FAILED"),
    "AUTHORIZATION_ERROR": Decision("stop_account", "ACCOUNT_NOT_ACCESSIBLE"),
    "QUERY_ERROR": Decision("stop_account", "QUERY_ERROR"),
    "UNSUPPORTED_VERSION": Decision("stop_run", "API_VERSION_UNSUPPORTED"),
}
_OTHER = Decision("stop_account", "SOURCE_ERROR")

# Error families of a GoogleAdsFailure that carry a decision of their own.
_FAILURE_FIELDS = {
    "quota_error": None,  # the enum value (RESOURCE_EXHAUSTED, ...) is the kind
    "authentication_error": "AUTHENTICATION_ERROR",
    "authorization_error": "AUTHORIZATION_ERROR",
    "query_error": "QUERY_ERROR",
}
# gRPC status codes (by name) that are kinds on their own.
_GRPC_KINDS = {
    "UNAVAILABLE": "UNAVAILABLE",
    "DEADLINE_EXCEEDED": "DEADLINE_EXCEEDED",
    "INTERNAL": "INTERNAL",
    "UNAUTHENTICATED": "AUTHENTICATION_ERROR",
    "UNIMPLEMENTED": "UNSUPPORTED_VERSION",
    "NOT_FOUND": "UNSUPPORTED_VERSION",
}


def classify(kind: str) -> Decision:
    return _DECISIONS.get(kind, _OTHER)


def _name(value: Any) -> str:
    """Name of an enum value (library enums, stand-ins) or the string itself."""
    return str(getattr(value, "name", value))


def _failure_kind(failure: Any) -> str | None:
    for error in getattr(failure, "errors", None) or ():
        code = getattr(error, "error_code", None)
        if code is None:
            continue
        for field, kind in _FAILURE_FIELDS.items():
            value = getattr(code, field, None)
            if value:  # enum 0 (UNSPECIFIED) and None are both falsy
                return _name(value) if kind is None else kind
    return None


def error_kind(exc: BaseException) -> str:
    """Map a library exception, or the fake's `FakeGoogleAdsError`, to a `kind` string."""
    kind = getattr(exc, "kind", None)  # FakeGoogleAdsError
    if isinstance(kind, str):
        return kind
    failure = getattr(exc, "failure", None)  # GoogleAdsException
    if failure is not None:
        found = _failure_kind(failure)
        if found is not None:
            return found
    if type(exc).__name__ == "RefreshError":  # google.auth: revoked/expired refresh token
        return "AUTHENTICATION_ERROR"
    for source in (exc, getattr(exc, "error", None)):  # grpc.RpcError, or wrapped by the library
        code = getattr(source, "code", None)
        if callable(code):
            try:
                name = _name(code())
            except Exception:  # noqa: BLE001 - any odd shape falls through to "other"
                continue
            if name in _GRPC_KINDS:
                return _GRPC_KINDS[name]
    return "OTHER"


def retry_delay_seconds(exc: BaseException) -> float | None:
    """The wait the server asked for (`QuotaErrorDetails.retry_delay`), when it sent one."""
    direct = getattr(exc, "retry_delay", None)
    if isinstance(direct, int | float):
        return float(direct) if direct > 0 else None
    failure = getattr(exc, "failure", None)
    for error in getattr(failure, "errors", None) or ():
        details = getattr(getattr(error, "details", None), "quota_error_details", None)
        delay = getattr(details, "retry_delay", None)
        if delay is None:
            continue
        if hasattr(delay, "total_seconds"):  # proto-plus gives a timedelta (0 when absent)
            seconds = float(delay.total_seconds())
        else:
            seconds = float(getattr(delay, "seconds", 0)) + float(getattr(delay, "nanos", 0)) / 1e9
        if seconds > 0:
            return seconds
    return None
