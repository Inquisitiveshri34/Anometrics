"""Unit tests for password hashing, access tokens, refresh tokens and the auth settings."""

from __future__ import annotations

import base64
import json
import uuid
from datetime import timedelta

import jwt
import pytest

from anometrics.core.config import DEV_JWT_SIGNING_KEY, Settings
from anometrics.core.security import (
    TokenExpired,
    TokenInvalid,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)

USER_ID = uuid.uuid4()


def test_password_round_trip_uses_argon2id_with_a_salt():
    first = hash_password("correct-horse-battery")
    second = hash_password("correct-horse-battery")
    assert first.startswith("$argon2id$")
    assert first != second
    assert verify_password("correct-horse-battery", first)
    assert not verify_password("correct-horse-batterY", first)


def test_verify_password_rejects_a_malformed_hash():
    assert verify_password("anything", "not-a-hash") is False


def test_access_token_carries_the_documented_claims():
    claims = decode_access_token(create_access_token(USER_ID, is_admin=True))
    assert claims.user_id == USER_ID
    assert claims.is_admin is True
    assert claims.expires_at - claims.issued_at == timedelta(minutes=15)
    assert claims.token_id


def test_access_token_ids_are_unique():
    ids = {
        decode_access_token(create_access_token(USER_ID, is_admin=False)).token_id for _ in range(5)
    }
    assert len(ids) == 5


def test_expired_token_raises_token_expired():
    token = create_access_token(USER_ID, is_admin=False, ttl=timedelta(seconds=-5))
    with pytest.raises(TokenExpired):
        decode_access_token(token)


def test_tampered_token_raises_token_invalid():
    header, payload, signature = create_access_token(USER_ID, is_admin=False).split(".")
    forged = json.loads(base64.urlsafe_b64decode(payload + "=="))
    forged["adm"] = True
    new_payload = base64.urlsafe_b64encode(json.dumps(forged).encode()).rstrip(b"=").decode()
    with pytest.raises(TokenInvalid):
        decode_access_token(f"{header}.{new_payload}.{signature}")


def test_token_signed_with_another_key_is_invalid():
    token = jwt.encode(
        {"sub": str(USER_ID), "iat": 1, "exp": 9999999999, "jti": "x", "adm": False},
        "some-other-key-some-other-key-some-other-key",
        algorithm="HS256",
    )
    with pytest.raises(TokenInvalid):
        decode_access_token(token)


def test_unsigned_token_is_invalid():
    token = jwt.encode(
        {"sub": str(USER_ID), "iat": 1, "exp": 9999999999, "jti": "x"}, None, algorithm="none"
    )
    with pytest.raises(TokenInvalid):
        decode_access_token(token)


@pytest.mark.parametrize("token", ["", "abc", "a.b.c"])
def test_garbage_is_invalid(token):
    with pytest.raises(TokenInvalid):
        decode_access_token(token)


def test_token_without_required_claims_is_invalid():
    token = jwt.encode({"sub": str(USER_ID)}, DEV_JWT_SIGNING_KEY, algorithm="HS256")
    with pytest.raises(TokenInvalid):
        decode_access_token(token)


def test_refresh_tokens_are_long_unique_and_hashed_with_sha256():
    first, second = new_refresh_token(), new_refresh_token()
    assert first != second
    assert len(base64.urlsafe_b64decode(first + "=")) >= 32  # at least 256 bits
    digest = hash_refresh_token(first)
    assert digest == hash_refresh_token(first) != first
    assert len(digest) == 64 and int(digest, 16) >= 0


def test_cloud_requires_a_signing_key():
    with pytest.raises(ValueError, match="JWT_SIGNING_KEY"):
        Settings(anometrics_env="cloud", jwt_signing_key="")


def test_local_and_ci_fall_back_to_the_dev_key():
    for env in ("local", "ci"):
        assert Settings(anometrics_env=env).jwt_signing_key == DEV_JWT_SIGNING_KEY


def test_cookie_secure_only_in_the_cloud():
    assert Settings(anometrics_env="cloud", jwt_signing_key="k" * 32).cookie_secure is True
    assert Settings(anometrics_env="local").cookie_secure is False
    assert Settings(anometrics_env="ci").cookie_secure is False


def test_default_lifetimes():
    settings = Settings(anometrics_env="local")
    assert (settings.access_token_minutes, settings.refresh_token_days) == (15, 7)
    assert settings.demo_password == "demo-password-123"


def test_cloud_signing_key_must_be_long_enough():
    with pytest.raises(ValueError, match="JWT_SIGNING_KEY"):
        Settings(anometrics_env="cloud", jwt_signing_key="short")


def test_cloud_engine_needs_an_explicit_database_url(monkeypatch: pytest.MonkeyPatch):
    from anometrics.core.config import get_settings

    # The integration fixtures set DATABASE_URL for the app; this unit test is about the
    # absence of one, so it must not inherit whatever ran before it.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(anometrics_env="cloud", jwt_signing_key="k" * 32).require_explicit_database_url()
    Settings(
        anometrics_env="cloud", jwt_signing_key="k" * 32, database_url="postgresql+psycopg://u@h/d"
    ).require_explicit_database_url()
    Settings(anometrics_env="local").require_explicit_database_url()
    get_settings.cache_clear()
