"""Request and response bodies for login, refresh and `/me`."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=1024)  # capped: hashing is deliberately slow


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    is_admin: bool


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"  # noqa: S105 - the OAuth token type, not a secret
    expires_in: int
    user: UserOut


class AccountRef(BaseModel):
    id: uuid.UUID
    name: str


class MeResponse(BaseModel):
    id: uuid.UUID
    email: str
    is_admin: bool
    accounts: list[AccountRef]
