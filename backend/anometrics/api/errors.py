"""Exception handlers that turn every failure into RFC 9457 `application/problem+json`."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from anometrics.core.errors import AnometricsError
from anometrics.core.logging import get_logger

PROBLEM_MEDIA_TYPE = "application/problem+json"
_TYPE_BASE = "https://anometrics.example/problems/"
_log = get_logger("api")

# code -> (status, title)
_PROBLEMS: dict[str, tuple[int, str]] = {
    "BAD_REQUEST": (400, "The request is not valid"),
    "UNAUTHENTICATED": (401, "Please sign in"),
    "TOKEN_EXPIRED": (401, "Your session has expired"),
    "INVALID_CREDENTIALS": (401, "Email or password is incorrect"),
    "FORBIDDEN": (403, "You are not allowed to do that"),
    "CSRF_CHECK_FAILED": (403, "The request could not be verified"),
    "NOT_FOUND": (404, "Not found"),
    "METHOD_NOT_ALLOWED": (405, "Method not allowed"),
    "CONFLICT": (409, "That conflicts with the current state"),
    "JOB_ALREADY_RUNNING": (409, "That job is already running"),
    "INVALID_STATUS_TRANSITION": (409, "That status change is not allowed"),
    "VALIDATION_FAILED": (422, "Some fields are not valid"),
    "TOO_MANY_ATTEMPTS": (429, "Too many failed attempts"),
    "INTERNAL_ERROR": (500, "Something went wrong"),
    "NOT_READY": (503, "Not ready to serve requests"),
}
_STATUS_CODES = {status: code for code, (status, _) in _PROBLEMS.items()}


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", None) or f"req_{uuid.uuid4().hex}")


def problem_response(
    request: Request,
    *,
    code: str,
    detail: str,
    status: int | None = None,
    title: str | None = None,
    errors: list[dict[str, str]] | None = None,
) -> JSONResponse:
    default_status, default_title = _PROBLEMS.get(code, (500, "Something went wrong"))
    status = status or default_status
    body: dict[str, Any] = {
        "type": _TYPE_BASE + code.lower().replace("_", "-"),
        "title": title or default_title,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "code": code,
        "request_id": _request_id(request),
        "errors": errors,
    }
    return JSONResponse(body, status_code=status, media_type=PROBLEM_MEDIA_TYPE)


def _field_name(loc: tuple[Any, ...]) -> str:
    parts = [str(part) for part in loc if part not in ("query", "path", "body", "header")]
    return ".".join(parts) or "request"


async def _validation_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = [
        {"field": _field_name(tuple(err.get("loc", ()))), "message": str(err.get("msg", ""))}
        for err in exc.errors()
    ]
    return problem_response(
        request, code="VALIDATION_FAILED", detail="Some fields are not valid.", errors=errors
    )


async def _http_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = _STATUS_CODES.get(
        exc.status_code, "BAD_REQUEST" if exc.status_code < 500 else "INTERNAL_ERROR"
    )
    detail = "That page or record does not exist." if exc.status_code == 404 else str(exc.detail)
    return problem_response(request, code=code, detail=detail, status=exc.status_code)


async def _app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AnometricsError)
    errors = getattr(exc, "errors", None)
    status = _PROBLEMS.get(exc.code, (500, ""))[0]
    if status >= 500:
        _log.error("request_failed", code=exc.code, error=exc.message)
    return problem_response(request, code=exc.code, detail=exc.message, errors=errors)


async def _unexpected_handler(request: Request, exc: Exception) -> JSONResponse:
    _log.error("unhandled_exception", error=repr(exc), exc_info=exc)
    return problem_response(
        request, code="INTERNAL_ERROR", detail="Something went wrong on our side. Please try again."
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(StarletteHTTPException, _http_handler)
    app.add_exception_handler(AnometricsError, _app_error_handler)
    app.add_exception_handler(Exception, _unexpected_handler)
