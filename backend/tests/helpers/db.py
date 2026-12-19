"""Helpers for tests that need a real PostgreSQL database."""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_TEST_URL = "postgresql+psycopg://anometrics:anometrics@localhost:5432/anometrics_test"


def database_url_for_tests() -> str:
    return os.environ.get("DATABASE_URL_TEST", DEFAULT_TEST_URL)


def ensure_database(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": target.database}
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    finally:
        admin.dispose()


def alembic_config(url: str):
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "anometrics" / "db" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def reset_app_caches() -> None:
    from anometrics.core.config import get_settings

    get_settings.cache_clear()
    try:
        from anometrics.db import session as db_session
    except ImportError:
        return
    for name in ("get_engine", "get_session_factory"):
        fn = getattr(db_session, name, None)
        if fn is not None and hasattr(fn, "cache_clear"):
            if name == "get_engine":
                try:
                    fn().dispose()
                except Exception:  # noqa: BLE001 - engine may not exist yet
                    pass
            fn.cache_clear()


def truncate_all(engine: Engine) -> None:
    with engine.begin() as conn:
        tables = conn.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        ).scalars().all()
        if tables:
            quoted = ", ".join(f'"{name}"' for name in tables)
            conn.execute(text(f"TRUNCATE {quoted} RESTART IDENTITY CASCADE"))
