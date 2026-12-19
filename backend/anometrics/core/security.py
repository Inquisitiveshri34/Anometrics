"""Password hashing (argon2id), access tokens (HS256 JWT) and refresh-token helpers."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from anometrics.core.config import get_settings
from anometrics.core.errors import TokenExpired, TokenInvalid

__all__ = [
    "TokenClaims",
    "TokenExpired",
    "TokenInvalid",
    "create_access_token",
    "decode_access_token",
    "hash_password",
    "hash_refresh_token",
    "new_refresh_token",
    "verify_password",
]

ALGORITHM = "HS256"
_hasher = PasswordHasher()  # argon2id with the library's current recommended parameters


@dataclass(frozen=True, slots=True)
class TokenClaims:
    user_id: uuid.UUID
    is_admin: bool
    issued_at: datetime
    expires_at: datetime
    token_id: str


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(user_id: uuid.UUID, *, is_admin: bool, ttl: timedelta | None = None) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    ttl = ttl if ttl is not None else timedelta(minutes=settings.access_token_minutes)
    claims = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "jti": uuid.uuid4().hex,
        "adm": is_admin,
    }
    return jwt.encode(claims, settings.jwt_signing_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> TokenClaims:
    """Verify signature and expiry. Raises `TokenExpired` or `TokenInvalid`."""
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_signing_key,
            algorithms=[ALGORITHM],  # pins HS256: rejects `alg: none` and key-confusion tokens
            options={"require": ["sub", "iat", "exp", "jti"]},
        )
        return TokenClaims(
            user_id=uuid.UUID(str(payload["sub"])),
            is_admin=bool(payload.get("adm", False)),
            issued_at=datetime.fromtimestamp(payload["iat"], UTC),
            expires_at=datetime.fromtimestamp(payload["exp"], UTC),
            token_id=str(payload["jti"]),
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpired("The access token has expired.") from exc
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise TokenInvalid("The access token is not valid.") from exc


def new_refresh_token() -> str:
    """256 bits of randomness, URL-safe."""
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
