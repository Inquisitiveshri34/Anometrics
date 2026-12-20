"""Mailers: retry timing, the SMTP message and the backend switch."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any

import pytest

from anometrics.alerts import mailer as mail
from anometrics.core.config import Settings


class Flaky:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def send(self, to: str, subject: str, text: str, html: str) -> None:
        self.calls += 1
        if self.calls <= self.failures:
            raise ConnectionError(f"boom {self.calls}")


def _send(m: mail.Mailer, base: float, sleeps: list[float]) -> mail.Delivery:
    return mail.send_with_retry(
        m, "a@b.c", "s", "t", "<p>h</p>", base_seconds=base, sleep=sleeps.append
    )


def test_first_attempt_success_does_not_wait() -> None:
    sleeps: list[float] = []
    assert _send(Flaky(0), 2, sleeps) == mail.Delivery(True, 1)
    assert sleeps == []


def test_waits_follow_the_configured_base() -> None:
    sleeps: list[float] = []
    delivery = _send(Flaky(2), 3, sleeps)
    assert delivery == mail.Delivery(True, 3)
    assert sleeps == [3, 6]


def test_three_failures_give_up_with_the_last_error() -> None:
    sleeps: list[float] = []
    flaky = Flaky(5)
    delivery = _send(flaky, 1.5, sleeps)
    assert flaky.calls == 3 and sleeps == [1.5, 3.0]
    assert not delivery.sent and delivery.attempts == 3
    assert delivery.error is not None and "boom 3" in delivery.error


def test_base_zero_never_sleeps_long() -> None:
    sleeps: list[float] = []
    _send(Flaky(5), 0, sleeps)
    assert sleeps == [0, 0]


def test_memory_and_failing_mailers() -> None:
    mail.clear_memory_outbox()
    mail.MemoryMailer().send("to@x.y", "sub", "txt", "<b>h</b>")
    assert mail.memory_outbox() == [
        {"to": "to@x.y", "subject": "sub", "text": "txt", "html": "<b>h</b>"}
    ]
    mail.clear_memory_outbox()
    assert mail.memory_outbox() == []
    with pytest.raises(ConnectionError):
        mail.FailingMailer().send("to@x.y", "s", "t", "h")


def test_message_is_multipart_with_text_then_html() -> None:
    message = mail.build_message(
        "from@x.y", "to@x.y", "Subject é", "plain body", "<p>html body</p>"
    )
    assert message["To"] == "to@x.y" and message["From"] == "from@x.y"
    assert message["Subject"] == "Subject é"
    assert message.get_content_type() == "multipart/alternative"
    parts = list(message.iter_parts())
    assert [p.get_content_type() for p in parts] == ["text/plain", "text/html"]
    assert "plain body" in parts[0].get_content() and "html body" in parts[1].get_content()


def test_smtp_mailer_sends_one_message(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class FakeSmtp:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            seen["server"] = (host, port)

        def __enter__(self) -> FakeSmtp:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def starttls(self) -> None:
            seen["tls"] = True

        def login(self, user: str, password: str) -> None:
            seen["login"] = (user, password)

        def send_message(self, message: EmailMessage) -> None:
            seen["message"] = message

    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    mailer = mail.SmtpMailer(
        host="smtp.test", port=587, sender="alerts@x.y", username="u", password="p", use_tls=True
    )
    mailer.send("to@x.y", "Hi", "text", "<p>html</p>")
    assert seen["server"] == ("smtp.test", 587) and seen["tls"] and seen["login"] == ("u", "p")
    assert seen["message"].get_content_type() == "multipart/alternative"


def test_get_mailer_follows_mail_backend() -> None:
    assert isinstance(mail.get_mailer(Settings(mail_backend="memory")), mail.MemoryMailer)
    assert isinstance(mail.get_mailer(Settings(mail_backend="failing")), mail.FailingMailer)
    smtp = mail.get_mailer(Settings(mail_backend="smtp"))
    assert isinstance(smtp, mail.SmtpMailer)
