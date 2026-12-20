"""Google Ads accounts: build the source from the database and register new accounts."""

from __future__ import annotations

import re

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from anometrics.core.config import Settings, get_settings
from anometrics.core.errors import AnometricsError
from anometrics.repositories import accounts as accounts_repo
from anometrics.sources.base import AccountInfo
from anometrics.sources.google_ads import GoogleAdsSource

_CUSTOMER_ID = re.compile(r"\d{10}")


def normalize_customer_id(value: str) -> str:
    """`123-456-7890` -> `1234567890`; anything else that is not 10 digits is refused."""
    customer_id = value.replace("-", "").strip()
    if not _CUSTOMER_ID.fullmatch(customer_id):
        raise AnometricsError(
            f"{value!r} is not a Google Ads customer ID (10 digits)", "INVALID_CUSTOMER_ID"
        )
    return customer_id


def has_active_accounts(engine: Engine) -> bool:
    """Whether any active `google_ads` account exists (checked without touching Google Ads)."""
    with Session(engine) as session:
        return bool(accounts_repo.get_active_accounts(session, "google_ads"))


def build_source(engine: Engine, settings: Settings | None = None) -> GoogleAdsSource:
    """A source whose accounts are the active `google_ads` accounts in the database."""

    def active_accounts() -> list[AccountInfo]:
        with Session(engine) as session:
            return [
                AccountInfo(a.external_id, a.name, a.currency_code, a.time_zone)
                for a in accounts_repo.get_active_accounts(session, "google_ads")
            ]

    return GoogleAdsSource(settings or get_settings(), accounts=active_accounts)


def add_account(engine: Engine, customer_id: str, settings: Settings | None = None) -> AccountInfo:
    """Read the customer's metadata from Google Ads and create (or refresh) its account row."""
    info = build_source(engine, settings).fetch_account(normalize_customer_id(customer_id))
    with Session(engine) as session, session.begin():
        accounts_repo.upsert_account(session, "google_ads", info)
    return info
