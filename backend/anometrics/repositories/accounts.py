"""Accounts and their detection settings."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from anometrics.sources.base import AccountInfo

DEFAULT_LOOKBACK_DAYS = 3


@dataclass(frozen=True, slots=True)
class AccountRecord:
    id: uuid.UUID
    source: str
    external_id: str
    name: str
    currency_code: str
    time_zone: str


def upsert_account(
    session: Session, source: str, info: AccountInfo, dataset_id: str | None = None
) -> uuid.UUID:
    """Insert or update the account keyed by `(source, external_id)`; ensure its settings row."""
    account_id = session.execute(
        text(
            "INSERT INTO accounts "
            "  (source, external_id, name, currency_code, time_zone, dataset_id) "
            "VALUES (:source, :external_id, :name, :currency, :tz, :dataset_id) "
            "ON CONFLICT (source, external_id) DO UPDATE SET "
            "  name = EXCLUDED.name, currency_code = EXCLUDED.currency_code, "
            "  time_zone = EXCLUDED.time_zone, "
            "  dataset_id = COALESCE(EXCLUDED.dataset_id, accounts.dataset_id), "
            "  updated_at = CASE WHEN (accounts.name, accounts.currency_code, accounts.time_zone) "
            "    IS DISTINCT FROM (EXCLUDED.name, EXCLUDED.currency_code, EXCLUDED.time_zone) "
            "    THEN now() ELSE accounts.updated_at END "
            "RETURNING id"
        ),
        {
            "source": source,
            "external_id": info.external_id,
            "name": info.name,
            "currency": info.currency_code,
            "tz": info.time_zone,
            "dataset_id": dataset_id,
        },
    ).scalar_one()
    session.execute(
        text(
            "INSERT INTO detection_settings (account_id) VALUES (:account_id) "
            "ON CONFLICT (account_id) DO NOTHING"
        ),
        {"account_id": account_id},
    )
    assert isinstance(account_id, uuid.UUID)
    return account_id


def get_active_accounts(session: Session, source: str | None = None) -> list[AccountRecord]:
    rows = session.execute(
        text(
            "SELECT id, source, external_id, name, currency_code, time_zone FROM accounts "
            "WHERE is_active AND (CAST(:source AS text) IS NULL OR source = :source) "
            "ORDER BY external_id"
        ),
        {"source": source},
    ).all()
    return [AccountRecord(*row) for row in rows]


def get_lookback_days(session: Session, account_id: uuid.UUID) -> int:
    value = session.execute(
        text("SELECT lookback_days FROM detection_settings WHERE account_id = :a"),
        {"a": account_id},
    ).scalar()
    return int(value) if value is not None else DEFAULT_LOOKBACK_DAYS
