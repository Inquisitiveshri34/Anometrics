"""Users, account links, refresh tokens and login attempts."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True, slots=True)
class UserRecord:
    id: uuid.UUID
    email: str
    password_hash: str
    is_admin: bool
    is_active: bool


@dataclass(frozen=True, slots=True)
class RefreshRecord:
    id: uuid.UUID
    user_id: uuid.UUID
    family_id: uuid.UUID
    expires_at: datetime
    revoked_at: datetime | None


@dataclass(frozen=True, slots=True)
class LinkedAccount:
    id: uuid.UUID
    name: str


_USER_COLUMNS = "id, email, password_hash, is_admin, is_active"


def _user(row: object) -> UserRecord:
    return UserRecord(*row)  # type: ignore[misc]


def get_by_email(session: Session, email: str) -> UserRecord | None:
    row = session.execute(
        text(f"SELECT {_USER_COLUMNS} FROM users WHERE lower(email) = lower(:email)"),
        {"email": email},
    ).one_or_none()
    return _user(row) if row else None


def get_by_id(session: Session, user_id: uuid.UUID) -> UserRecord | None:
    row = session.execute(
        text(f"SELECT {_USER_COLUMNS} FROM users WHERE id = :id"), {"id": user_id}
    ).one_or_none()
    return _user(row) if row else None


def create_user(
    session: Session, email: str, password_hash: str, *, is_admin: bool
) -> UserRecord | None:
    """Insert a user; `None` when the email (case-insensitive) already exists."""
    row = session.execute(
        text(
            "INSERT INTO users (email, password_hash, is_admin) VALUES (:email, :hash, :admin) "
            "ON CONFLICT (lower(email)) DO NOTHING "
            f"RETURNING {_USER_COLUMNS}"
        ),
        {"email": email, "hash": password_hash, "admin": is_admin},
    ).one_or_none()
    return _user(row) if row else None


def update_user(
    session: Session, user_id: uuid.UUID, *, password_hash: str, is_admin: bool
) -> None:
    session.execute(
        text("UPDATE users SET password_hash = :hash, is_admin = :admin WHERE id = :id"),
        {"hash": password_hash, "admin": is_admin, "id": user_id},
    )


def mark_logged_in(session: Session, user_id: uuid.UUID, at: datetime) -> None:
    session.execute(
        text("UPDATE users SET last_login_at = :at WHERE id = :id"), {"at": at, "id": user_id}
    )


# -- account links -------------------------------------------------------------------------------


def find_account_ids_by_external_id(session: Session, external_id: str) -> list[uuid.UUID]:
    rows = session.execute(
        text("SELECT id FROM accounts WHERE external_id = :external_id"),
        {"external_id": external_id},
    ).all()
    return [row[0] for row in rows]


def link_account(session: Session, user_id: uuid.UUID, account_id: uuid.UUID) -> None:
    session.execute(
        text(
            "INSERT INTO user_accounts (user_id, account_id) VALUES (:user_id, :account_id) "
            "ON CONFLICT DO NOTHING"
        ),
        {"user_id": user_id, "account_id": account_id},
    )


def scope_account_ids(session: Session, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Active accounts linked to the user. Read on every request, so new links apply at once."""
    rows = session.execute(
        text(
            "SELECT a.id FROM user_accounts ua JOIN accounts a ON a.id = ua.account_id "
            "WHERE ua.user_id = :user_id AND a.is_active ORDER BY a.name"
        ),
        {"user_id": user_id},
    ).all()
    return [row[0] for row in rows]


def linked_accounts(session: Session, user_id: uuid.UUID) -> list[LinkedAccount]:
    rows = session.execute(
        text(
            "SELECT a.id, a.name FROM user_accounts ua JOIN accounts a ON a.id = ua.account_id "
            "WHERE ua.user_id = :user_id AND a.is_active ORDER BY a.name"
        ),
        {"user_id": user_id},
    ).all()
    return [LinkedAccount(*row) for row in rows]


# -- refresh tokens ------------------------------------------------------------------------------


def insert_refresh_token(
    session: Session,
    user_id: uuid.UUID,
    token_hash: str,
    family_id: uuid.UUID,
    expires_at: datetime,
) -> None:
    session.execute(
        text(
            "INSERT INTO refresh_tokens (user_id, token_hash, family_id, expires_at) "
            "VALUES (:user_id, :token_hash, :family_id, :expires_at)"
        ),
        {
            "user_id": user_id,
            "token_hash": token_hash,
            "family_id": family_id,
            "expires_at": expires_at,
        },
    )


def find_refresh_token(session: Session, token_hash: str) -> RefreshRecord | None:
    """Look a token up by hash and lock the row, so two concurrent refreshes cannot both rotate."""
    row = session.execute(
        text(
            "SELECT id, user_id, family_id, expires_at, revoked_at FROM refresh_tokens "
            "WHERE token_hash = :token_hash FOR UPDATE"
        ),
        {"token_hash": token_hash},
    ).one_or_none()
    return RefreshRecord(*row) if row else None


def revoke_token(session: Session, token_id: uuid.UUID, at: datetime) -> None:
    session.execute(
        text("UPDATE refresh_tokens SET revoked_at = :at WHERE id = :id AND revoked_at IS NULL"),
        {"at": at, "id": token_id},
    )


def revoke_family(session: Session, family_id: uuid.UUID, at: datetime) -> None:
    session.execute(
        text(
            "UPDATE refresh_tokens SET revoked_at = :at "
            "WHERE family_id = :family_id AND revoked_at IS NULL"
        ),
        {"at": at, "family_id": family_id},
    )


# -- login attempts ------------------------------------------------------------------------------


def record_login_attempt(session: Session, email: str, *, succeeded: bool, at: datetime) -> None:
    session.execute(
        text(
            "INSERT INTO login_attempts (email, succeeded, attempted_at) "
            "VALUES (:email, :succeeded, :at)"
        ),
        {"email": email, "succeeded": succeeded, "at": at},
    )


def count_recent_failures(session: Session, email: str, since: datetime) -> int:
    """Failed attempts for `email` since `since`, not counting any before the last success."""
    value = session.execute(
        text(
            "SELECT count(*) FROM login_attempts f "
            "WHERE f.email = :email AND NOT f.succeeded AND f.attempted_at >= :since "
            "AND f.attempted_at > COALESCE((SELECT max(s.attempted_at) FROM login_attempts s "
            "                               WHERE s.email = :email AND s.succeeded), "
            "                              '-infinity'::timestamptz)"
        ),
        {"email": email, "since": since},
    ).scalar_one()
    return int(value)
