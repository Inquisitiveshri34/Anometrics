"""Application settings, read from the environment (and `.env` when present)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Fixed key for `local` and `ci` only; `ANOMETRICS_ENV=cloud` refuses to start without a real one.
DEV_JWT_SIGNING_KEY = "dev-only-not-secret-dev-only-not-secret"


class Settings(BaseSettings):
    """Runtime settings. No env prefix: field `log_level` reads `LOG_LEVEL`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anometrics_env: Literal["local", "ci", "cloud"] = "local"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://anometrics:anometrics@localhost:5432/anometrics"
    app_base_url: str = "http://localhost:4200"
    database_url_test: str = (
        "postgresql+psycopg://anometrics:anometrics@localhost:5432/anometrics_test"
    )
    jwt_signing_key: str = ""
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    demo_password: str = "demo-password-123"
    # Time zone used to word times in the stale-data banner (PR-22).
    display_time_zone: str = "Asia/Kolkata"
    # Email (PR-20). `smtp` sends through MAIL_HOST; `memory` and `failing` are for tests only.
    mail_backend: Literal["smtp", "memory", "failing"] = "smtp"
    mail_host: str = "localhost"
    mail_port: int = 1025
    mail_from: str = "alerts@anometrics.local"
    mail_username: str = ""
    mail_password: str = ""
    mail_use_tls: bool = False
    mail_retry_base_seconds: float = 2.0
    # Google Ads source (PR-21). Credentials (GOOGLE_ADS_*) are read by the client library itself.
    google_ads_api_version: str = Field(
        default="v26", validation_alias="ANOMETRICS_GOOGLE_ADS_API_VERSION"
    )
    google_ads_fake: str = Field(default="", validation_alias="ANOMETRICS_GOOGLE_ADS_FAKE")
    backoff_base_seconds: float = Field(
        default=2.0, validation_alias="ANOMETRICS_BACKOFF_BASE_SECONDS"
    )

    @model_validator(mode="after")
    def _check_signing_key(self) -> Settings:
        if not self.jwt_signing_key:
            if self.anometrics_env == "cloud":
                raise ValueError("JWT_SIGNING_KEY is required when ANOMETRICS_ENV=cloud")
            self.jwt_signing_key = DEV_JWT_SIGNING_KEY
        return self

    @property
    def cookie_secure(self) -> bool:
        """The refresh cookie is `Secure` only in the cloud (local development is plain HTTP)."""
        return self.anometrics_env == "cloud"


@lru_cache
def get_settings() -> Settings:
    return Settings()
