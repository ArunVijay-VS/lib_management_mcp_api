"""Fixtures shared by every test."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from library_books_api.config import Settings
from library_books_api.main import create_app
from library_books_api.repositories.books import BookRepository
from library_books_api.schemas.books import BookCategory, BookRequest
from library_books_api.services.isbn import comparison_form


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings given directly, so no test depends on this machine's environment."""
    return Settings(
        _env_file=None,
        host="127.0.0.1",
        port=8000,
        allowed_origin="http://127.0.0.1:5173",
        database_path=tmp_path / "data" / "books.db",
        log_path=tmp_path / "logs" / "api.log",
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://127.0.0.1:8000") as test_client:
        yield test_client


@pytest.fixture
def repository(settings: Settings) -> BookRepository:
    """The application's own database, to check what was really saved."""
    return BookRepository(settings.database_path)


@pytest.fixture
def book_1() -> dict[str, Any]:
    return {
        "title": "Physics Basics",
        "author": "Author 1",
        "isbn": "978-0-306-40615-7",
        "category": "Science",
        "numberOfCopies": 5,
    }


@pytest.fixture
def book_2() -> dict[str, Any]:
    return {
        "title": "World History",
        "author": "Author 2",
        "isbn": "0-8044-2957-X",
        "category": "History",
        "numberOfCopies": 0,
    }


@pytest.fixture
def book_3() -> dict[str, Any]:
    return {
        "title": "History of Physics",
        "author": "Author 1",
        "isbn": "978-0-14-044913-6",
        "category": "History",
        "numberOfCopies": 3,
    }


@pytest.fixture
def forty_five_books(client: TestClient, repository: BookRepository) -> None:
    """Title 01 to Title 45, added in reverse so that the order can't come from when they were added."""
    for number in range(45, 0, -1):
        first_twelve = f"978{number:09d}"
        isbn = next(first_twelve + digit for digit in "0123456789" if comparison_form(first_twelve + digit))
        repository.add(
            BookRequest(
                title=f"Title {number:02d}",
                author="Author 1",
                isbn=isbn,
                category=BookCategory.OTHER,
                number_of_copies=0,
            )
        )
