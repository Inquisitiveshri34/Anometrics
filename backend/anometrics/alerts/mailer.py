"""Sending email: SMTP in real use, in-memory and failing mailers for tests (FR-10, OD2).

`send_with_retry` makes up to three attempts and waits `base`, then `2 * base` seconds between
them (`MAIL_RETRY_BASE_SECONDS`; a third wait of `4 * base` would precede a fourth attempt).
"""

from __future__ import annotations

import smtplib
import time
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from anometrics.core.config import Settings
from anometrics.core.errors import AnometricsError

MAX_ATTEMPTS = 3
SMTP_TIMEOUT_SECONDS = 15


class Mailer(Protocol):
    def send(self, to: str, subject: str, text: str, html: str) -> None: ...


def build_message(sender: str, to: str, subject: str, text: str, html: str) -> EmailMessage:
    """A multipart/alternative message: plain text first, HTML second."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    return message


class SmtpMailer:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        sender: str,
        username: str = "",
        password: str = "",
        use_tls: bool = False,
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._username = username
        self._password = password
        self._use_tls = use_tls

    def send(self, to: str, subject: str, text: str, html: str) -> None:
        message = build_message(self._sender, to, subject, text, html)
        with smtplib.SMTP(self._host, self._port, timeout=SMTP_TIMEOUT_SECONDS) as smtp:
            if self._use_tls:
                smtp.starttls()
            if self._username:
                smtp.login(self._username, self._password)
            smtp.send_message(message)


_OUTBOX: list[dict[str, str]] = []


def memory_outbox() -> list[dict[str, str]]:
    """Every message the in-memory mailer has "sent" (keys: to, subject, text, html)."""
    return _OUTBOX


def clear_memory_outbox() -> None:
    _OUTBOX.clear()


class MemoryMailer:
    def send(self, to: str, subject: str, text: str, html: str) -> None:
        _OUTBOX.append({"to": to, "subject": subject, "text": text, "html": html})


class FailingMailer:
    """Always raises; used to test the failure path."""

    def send(self, to: str, subject: str, text: str, html: str) -> None:
        raise ConnectionError("mail delivery is switched off (MAIL_BACKEND=failing)")


def get_mailer(settings: Settings) -> Mailer:
    if settings.mail_backend == "memory":
        return MemoryMailer()
    if settings.mail_backend == "failing":
        return FailingMailer()
    if settings.anometrics_env == "cloud" and settings.mail_host == "localhost":
        raise AnometricsError(
            "MAIL_HOST must be set when ANOMETRICS_ENV=cloud", "MAIL_NOT_CONFIGURED"
        )
    return SmtpMailer(
        host=settings.mail_host,
        port=settings.mail_port,
        sender=settings.mail_from,
        username=settings.mail_username,
        password=settings.mail_password,
        use_tls=settings.mail_use_tls,
    )


@dataclass(frozen=True, slots=True)
class Delivery:
    sent: bool
    attempts: int
    error: str | None = None


def send_with_retry(
    mailer: Mailer,
    to: str,
    subject: str,
    text: str,
    html: str,
    *,
    base_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> Delivery:
    """Try up to three times, waiting `base`, then `2 * base` seconds in between."""
    error: str | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            mailer.send(to, subject, text, html)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"[:500]
            if attempt < MAX_ATTEMPTS:
                sleep(base_seconds * 2 ** (attempt - 1))
        else:
            return Delivery(True, attempt)
    return Delivery(False, MAX_ATTEMPTS, error)
