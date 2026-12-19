"""Login, silent refresh with rotation and reuse detection, logout, and the account scope."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.orm import Session

from anometrics.core.clock import Clock
from anometrics.core.config import Settings
from anometrics.core.errors import AnometricsError
from anometrics.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from anometrics.repositories import users as users_repo
from anometrics.repositories.users import LinkedAccount
from anometrics.repositories.users import UserRecord as UserRecord

MAX_FAILED_LOGINS = 5
LOCKOUT_WINDOW = timedelta(minutes=10)

# Verified against when the email is unknown, so both failures take about the same time.
_DUMMY_HASH = hash_password("not-a-real-password")


class InvalidCredentialsError(AnometricsError):
    code = "INVALID_CREDENTIALS"


class TooManyAttemptsError(AnometricsError):
    code = "TOO_MANY_ATTEMPTS"


class UnauthenticatedError(AnometricsError):
    code = "UNAUTHENTICATED"


class ForbiddenError(AnometricsError):
    code = "FORBIDDEN"


class CsrfCheckFailedError(AnometricsError):
    code = "CSRF_CHECK_FAILED"


@dataclass(frozen=True, slots=True)
class AuthResult:
    user: UserRecord
    access_token: str
    refresh_token: str
    expires_in: int


@dataclass(frozen=True, slots=True)
class MeView:
    user: UserRecord
    accounts: list[LinkedAccount]


def _normalise(email: str) -> str:
    return email.strip().lower()


def _issue(
    session: Session,
    settings: Settings,
    clock: Clock,
    user: UserRecord,
    family_id: uuid.UUID,
) -> AuthResult:
    refresh_token = new_refresh_token()
    users_repo.insert_refresh_token(
        session,
        user.id,
        hash_refresh_token(refresh_token),
        family_id,
        clock.now() + timedelta(days=settings.refresh_token_days),
    )
    return AuthResult(
        user=user,
        access_token=create_access_token(user.id, is_admin=user.is_admin),
        refresh_token=refresh_token,
        expires_in=settings.access_token_minutes * 60,
    )


def login(
    session: Session, settings: Settings, clock: Clock, email: str, password: str
) -> AuthResult:
    """Unknown email and wrong password fail the same way; 5 failures in 10 min lock the email."""
    key = _normalise(email)
    now = clock.now()
    if users_repo.count_recent_failures(session, key, now - LOCKOUT_WINDOW) >= MAX_FAILED_LOGINS:
        raise TooManyAttemptsError("Too many failed sign-in attempts. Try again in 10 minutes.")

    user = users_repo.get_by_email(session, key)
    if user is None:
        verify_password(password, _DUMMY_HASH)
        valid = False
    else:
        valid = verify_password(password, user.password_hash) and user.is_active
    users_repo.record_login_attempt(session, key, succeeded=valid, at=now)
    if user is None or not valid:
        session.commit()  # keep the failed attempt: it feeds the lockout
        raise InvalidCredentialsError("Check your email and password and try again.")

    users_repo.mark_logged_in(session, user.id, now)
    result = _issue(session, settings, clock, user, uuid.uuid4())
    session.commit()
    return result


def refresh(session: Session, settings: Settings, clock: Clock, token: str | None) -> AuthResult:
    """Rotate within the family. Presenting a revoked token revokes the whole family."""
    if not token:
        raise UnauthenticatedError("Please sign in.")
    now = clock.now()
    record = users_repo.find_refresh_token(session, hash_refresh_token(token))
    if record is None:
        raise UnauthenticatedError("Please sign in.")
    if record.revoked_at is not None:
        users_repo.revoke_family(session, record.family_id, now)  # reuse: assume theft
        session.commit()
        raise UnauthenticatedError("Please sign in again.")
    user = users_repo.get_by_id(session, record.user_id)
    if record.expires_at <= now or user is None or not user.is_active:
        raise UnauthenticatedError("Please sign in again.")
    users_repo.revoke_token(session, record.id, now)
    result = _issue(session, settings, clock, user, record.family_id)
    session.commit()
    return result


def logout(session: Session, clock: Clock, token: str | None) -> None:
    """Revoke the presented token's whole family. Unknown or missing tokens are ignored."""
    if not token:
        return
    record = users_repo.find_refresh_token(session, hash_refresh_token(token))
    if record is not None:
        users_repo.revoke_family(session, record.family_id, clock.now())
    session.commit()


# -- request-time helpers ------------------------------------------------------------------------


def get_active_user(session: Session, user_id: uuid.UUID) -> UserRecord:
    user = users_repo.get_by_id(session, user_id)
    if user is None or not user.is_active:
        raise UnauthenticatedError("Please sign in.")
    return user


def scope_for(session: Session, user_id: uuid.UUID) -> list[uuid.UUID]:
    return users_repo.scope_account_ids(session, user_id)


def me(session: Session, user: UserRecord) -> MeView:
    return MeView(user=user, accounts=users_repo.linked_accounts(session, user.id))


# -- CLI helpers ---------------------------------------------------------------------------------


def add_user(session: Session, email: str, password: str, *, is_admin: bool) -> UserRecord | None:
    """Create a user; `None` when the email already exists."""
    user = users_repo.create_user(
        session, _normalise(email), hash_password(password), is_admin=is_admin
    )
    session.commit()
    return user


def upsert_user(session: Session, email: str, password: str, *, is_admin: bool) -> UserRecord:
    """Create or update (password and admin flag) so seeding the same fixture twice is safe."""
    key = _normalise(email)
    existing = users_repo.get_by_email(session, key)
    if existing is None:
        user = users_repo.create_user(session, key, hash_password(password), is_admin=is_admin)
        assert user is not None
        return user
    users_repo.update_user(
        session, existing.id, password_hash=hash_password(password), is_admin=is_admin
    )
    return existing


def link_user_to_accounts(session: Session, email: str, external_ids: list[str]) -> None:
    """Link a user to accounts by external ID; raises if the user or any account is unknown."""
    user = users_repo.get_by_email(session, _normalise(email))
    if user is None:
        raise AnometricsError(f"No user with email {email}.", "USER_NOT_FOUND")
    account_ids: list[uuid.UUID] = []
    for external_id in external_ids:
        found = users_repo.find_account_ids_by_external_id(session, external_id)
        if not found:
            raise AnometricsError(
                f"No account with external ID {external_id}.", "ACCOUNT_NOT_FOUND"
            )
        account_ids.extend(found)
    for account_id in account_ids:
        users_repo.link_account(session, user.id, account_id)
    session.commit()
