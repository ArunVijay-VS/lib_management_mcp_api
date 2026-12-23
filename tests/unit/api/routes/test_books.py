"""Tests of the book operations."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from library_books_api.repositories.books import BookRepository

BOOKS = "/library/v1/books"


def codes(response: Response) -> list[str]:
    return [problem["code"] for problem in response.json()["problems"]]


def saved(repository: BookRepository, book_id: int) -> dict[str, Any] | None:
    book = repository.get(book_id)
    return book.model_dump(mode="json", by_alias=True) if book else None


class TestB05AddBook:
    def test_book_is_added(
        self, client: TestClient, repository: BookRepository, book_1: dict[str, Any]
    ) -> None:
        response = client.post(BOOKS, json=book_1)

        assert response.status_code == 201
        assert response.json() == {"bookId": 1, **book_1}
        assert response.headers["Location"] == "/library/v1/books/1"
        assert saved(repository, 1) == {"bookId": 1, **book_1}

    def test_incomplete_book_is_refused_and_not_saved(
        self, client: TestClient, repository: BookRepository, book_1: dict[str, Any]
    ) -> None:
        response = client.post(BOOKS, json={**book_1, "title": "", "numberOfCopies": 2.5})

        assert response.status_code == 400
        assert codes(response) == ["LIB-4001", "LIB-40012"]
        assert saved(repository, 1) is None

    def test_duplicate_is_named_with_the_other_problems(
        self, client: TestClient, repository: BookRepository, book_1: dict[str, Any]
    ) -> None:
        client.post(BOOKS, json=book_1)

        response = client.post(BOOKS, json={**book_1, "author": ""})

        assert response.status_code == 400
        assert codes(response) == ["LIB-4003", "LIB-4091"]
        assert saved(repository, 2) is None

    def test_problems_keep_the_contracts_field_order(
        self, client: TestClient, book_1: dict[str, Any]
    ) -> None:
        client.post(BOOKS, json=book_1)

        response = client.post(BOOKS, json={**book_1, "author": "", "category": "Sci-Fi"})

        assert codes(response) == ["LIB-4003", "LIB-4091", "LIB-4008"]

    def test_only_one_of_two_saves_together_is_recorded(
        self,
        client: TestClient,
        repository: BookRepository,
        book_1: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        both_checked = Barrier(2, timeout=10)
        find: Callable[[BookRepository, str], int | None] = BookRepository.find_by_isbn

        def find_then_wait(books: BookRepository, isbn_form: str) -> int | None:
            found = find(books, isbn_form)
            both_checked.wait()
            return found

        monkeypatch.setattr(BookRepository, "find_by_isbn", find_then_wait)
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda _: client.post(BOOKS, json=book_1), range(2)))

        added, refused = sorted(responses, key=lambda response: response.status_code)
        assert (added.status_code, refused.status_code) == (201, 409)
        assert refused.json()["problems"] == [
            {"code": "LIB-4091", "message": "A book with this ISBN is already recorded", "fieldName": "isbn"}
        ]
        assert repository.get(added.json()["bookId"]) is not None
        assert repository.get(2) is None


class TestB06GetBook:
    def test_recorded_book_is_returned_with_its_details(
        self, client: TestClient, book_1: dict[str, Any]
    ) -> None:
        client.post(BOOKS, json=book_1)

        response = client.get(f"{BOOKS}/1")

        assert response.status_code == 200
        assert response.json() == {"bookId": 1, **book_1}

    @pytest.mark.parametrize(
        "book_id", ["2", "abc", "0", "-1", "1.0", "1_0", "%201", "٢", "9223372036854775808", "9" * 5000]
    )
    def test_anything_else_is_not_recorded(
        self, book_id: str, client: TestClient, book_1: dict[str, Any]
    ) -> None:
        client.post(BOOKS, json=book_1)

        response = client.get(f"{BOOKS}/{book_id}")

        assert response.status_code == 404
        assert response.json()["problems"] == [
            {"code": "LIB-4041", "message": "This book is not recorded", "fieldName": None}
        ]
