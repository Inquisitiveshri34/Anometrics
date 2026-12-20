"""Exponential backoff with jitter for retryable source errors."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from typing import TypeVar

from anometrics.sources.google_ads_errors import Decision

T = TypeVar("T")


class BackoffPolicy:
    def __init__(
        self,
        base: float,
        factor: float = 2.0,
        max_attempts: int = 5,
        jitter: float = 0.25,
        sleeper: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self.base = base
        self.factor = factor
        self.max_attempts = max_attempts
        self.jitter = jitter
        self._sleeper = sleeper
        self._rng = rng or random.Random()

    def delay_for(self, attempt: int, server_retry_delay: float | None = None) -> float:
        """Seconds to wait after failed attempt number `attempt` (1-based).

        `base * factor**(attempt-1)` times a uniform factor in `[1 - jitter, 1 + jitter]`; never
        less than `server_retry_delay` when the server asked for a longer wait.
        """
        nominal = self.base * self.factor ** (attempt - 1)
        delay = nominal * self._rng.uniform(1 - self.jitter, 1 + self.jitter)
        if server_retry_delay is not None:
            delay = max(delay, server_retry_delay)
        return delay

    def call(
        self,
        fn: Callable[[], T],
        classify: Callable[[Exception], Decision],
        server_delay: Callable[[Exception], float | None] | None = None,
    ) -> T:
        """Run `fn`; on a `retry` decision sleep and try again, up to `max_attempts` in total.

        The last error is re-raised once the attempts are used up; any other decision re-raises
        immediately.
        """
        attempt = 1
        while True:
            try:
                return fn()
            except Exception as exc:
                if classify(exc).action != "retry" or attempt >= self.max_attempts:
                    raise
                hint = server_delay(exc) if server_delay is not None else None
                self._sleeper(self.delay_for(attempt, hint))
                attempt += 1
