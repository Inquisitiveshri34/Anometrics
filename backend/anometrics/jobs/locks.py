"""Per-account advisory locks so the same job never runs twice at once."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, text

from anometrics.core.errors import LockNotAcquired


@contextmanager
def advisory_lock(connection: Connection, job_type: str, account_id: uuid.UUID) -> Iterator[None]:
    """Hold the session-level advisory lock `'<job_type>:<account_id>'` for the block.

    `connection` must stay open (and not be returned to a pool) while the lock is held.
    Raises `LockNotAcquired` straight away when another session holds it.
    """
    params = {"job_type": job_type, "account_id": str(account_id)}
    key = "hashtextextended(CAST(:job_type AS text) || ':' || CAST(:account_id AS text), 0)"
    acquired = connection.execute(text(f"SELECT pg_try_advisory_lock({key})"), params).scalar()
    connection.commit()
    if not acquired:
        raise LockNotAcquired(f"{job_type} already running for account {account_id}")
    try:
        yield
    finally:
        connection.rollback()
        connection.execute(text(f"SELECT pg_advisory_unlock({key})"), params)
        connection.commit()


def is_held(engine: Engine, job_type: str, account_id: uuid.UUID) -> bool:
    """Whether another session holds the lock right now (it is released again at once)."""
    with engine.connect() as connection:
        try:
            with advisory_lock(connection, job_type, account_id):
                return False
        except LockNotAcquired:
            return True
