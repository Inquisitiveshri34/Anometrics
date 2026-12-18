"""Shared pytest fixtures. Later PRs add database and API helpers to this file."""
from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault("ANOMETRICS_ENV", "ci")


@pytest.fixture
def app() -> FastAPI:
    from anometrics.core.config import get_settings

    get_settings.cache_clear()
    from anometrics.main import create_app

    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
