"""Application error types carrying a stable machine-readable code."""

from __future__ import annotations


class AnometricsError(Exception):
    """Base class for handled failures. `code` is stable; `message` is for people."""

    code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class SourceError(AnometricsError):
    code = "SOURCE_ERROR"


class LockNotAcquired(AnometricsError):  # noqa: N818 - name fixed by the PR brief
    code = "LOCK_NOT_ACQUIRED"


class TokenExpired(AnometricsError):  # noqa: N818 - name fixed by the PR brief
    code = "TOKEN_EXPIRED"


class TokenInvalid(AnometricsError):  # noqa: N818 - name fixed by the PR brief
    code = "UNAUTHENTICATED"
