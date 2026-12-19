"""Application settings, read from the environment (and `.env` when present)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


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


@lru_cache
def get_settings() -> Settings:
    return Settings()
