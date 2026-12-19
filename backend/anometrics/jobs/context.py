"""What a running job carries around: its run id, the clock and a bound logger."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from structlog.typing import FilteringBoundLogger

from anometrics.core.clock import Clock


@dataclass(frozen=True, slots=True)
class RunContext:
    run_id: uuid.UUID
    clock: Clock
    logger: FilteringBoundLogger
