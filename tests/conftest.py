"""Fixtures shared by every test."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from library_books_api.config import Settings
from library_books_api.main import create_app


@pytest.fixture
def settings() -> Settings:
    """Settings given directly, so no test depends on this machine's environment."""
    return Settings(_env_file=None, host="127.0.0.1", port=8000, allowed_origin="http://127.0.0.1:5173")


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://127.0.0.1:8000") as test_client:
        yield test_client
