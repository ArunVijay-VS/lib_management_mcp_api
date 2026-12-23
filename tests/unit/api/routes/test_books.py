"""Tests of the book operations."""

import sqlite3
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

from library_books_api.config import Settings
from library_books_api.repositories.books import BookRepository
from library_books_api.services.books import BookService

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


def titles(response: Response) -> list[str]:
    return [book["title"] for book in response.json()["books"]]


def totals(response: Response) -> tuple[int, int, int]:
    body = response.json()
    return body["pageNumber"], body["totalPages"], body["totalMatchingBooks"]


class TestB07SearchBooks:
    @pytest.fixture(autouse=True)
    def three_books(
        self, client: TestClient, book_1: dict[str, Any], book_2: dict[str, Any], book_3: dict[str, Any]
    ) -> None:
        for book in (book_1, book_2, book_3):
            assert client.post(BOOKS, json=book).status_code == 201

    @pytest.mark.parametrize(
        ("search_text", "category", "expected_ids"),
        [
            ("physics", None, [3, 1]),
            ("AUTHOR 2", None, [2]),
            ("9780306", None, [1]),
            ("978 0 14", None, [3]),
            ("", "History", [3, 2]),
            ("physics", "History", [3]),
            ("", None, [3, 1, 2]),
            ("chemistry", None, []),
            ("  physics ", None, [3, 1]),
            ("   ", None, [3, 1, 2]),
            ("2957x", None, [2]),
            ("%", None, []),
            ("_", None, []),
            ("-", None, []),
        ],
    )
    def test_search(
        self, search_text: str, category: str | None, expected_ids: list[int], client: TestClient
    ) -> None:
        query = {"searchText": search_text} | ({"category": category} if category else {})

        response = client.get(BOOKS, params=query)

        assert response.status_code == 200
        assert [book["bookId"] for book in response.json()["books"]] == expected_ids
        assert totals(response) == (1, 1 if expected_ids else 0, len(expected_ids))

    def test_every_detail_is_listed(self, client: TestClient, book_2: dict[str, Any]) -> None:
        assert client.get(BOOKS, params={"searchText": "world"}).json() == {
            "books": [{"bookId": 2, **book_2}],
            "pageNumber": 1,
            "totalPages": 1,
            "totalMatchingBooks": 1,
        }

    def test_added_book_is_in_the_list(self, client: TestClient) -> None:
        assert titles(client.get(BOOKS)) == ["History of Physics", "Physics Basics", "World History"]

    def test_same_titles_are_in_the_order_they_were_added(
        self, client: TestClient, book_1: dict[str, Any]
    ) -> None:
        client.post(BOOKS, json={**book_1, "title": "PHYSICS BASICS", "isbn": "978-0-00-000002-6"})

        assert [book["bookId"] for book in client.get(BOOKS).json()["books"]] == [3, 1, 4, 2]


class TestB07Pages:
    @pytest.mark.usefixtures("forty_five_books")
    @pytest.mark.parametrize(
        ("page_number", "expected"),
        [
            (1, [f"Title {number:02d}" for number in range(1, 21)]),
            (3, [f"Title {number:02d}" for number in range(41, 46)]),
            (4, []),
            (2147483647, []),
        ],
    )
    def test_page(self, page_number: int, expected: list[str], client: TestClient) -> None:
        response = client.get(BOOKS, params={"pageNumber": page_number})

        assert titles(response) == expected
        assert totals(response) == (page_number, 3, 45)

    @pytest.mark.usefixtures("forty_five_books")
    def test_first_page_is_returned_when_none_is_given(self, client: TestClient) -> None:
        assert client.get(BOOKS).json() == client.get(BOOKS, params={"pageNumber": 1}).json()

    def test_no_books_recorded(self, client: TestClient) -> None:
        assert client.get(BOOKS).json() == {
            "books": [],
            "pageNumber": 1,
            "totalPages": 0,
            "totalMatchingBooks": 0,
        }


NEW_ISBN = "978-0-14-044913-6"
NOT_RECORDED = [{"code": "LIB-4041", "message": "This book is not recorded", "fieldName": None}]
DUPLICATE = [
    {"code": "LIB-4091", "message": "A book with this ISBN is already recorded", "fieldName": "isbn"}
]


class TestB08UpdateBook:
    @pytest.fixture(autouse=True)
    def two_books(self, client: TestClient, book_1: dict[str, Any], book_2: dict[str, Any]) -> None:
        for book in (book_1, book_2):
            assert client.post(BOOKS, json=book).status_code == 201

    @pytest.mark.parametrize("change", [{"title": "Another Title"}, {}])
    def test_book_with_a_new_isbn_is_added(
        self, change: dict[str, str], client: TestClient, book_1: dict[str, Any]
    ) -> None:
        response = client.post(BOOKS, json={**book_1, **change, "isbn": NEW_ISBN})

        assert response.status_code == 201
        assert response.json() == {"bookId": 3, **book_1, **change, "isbn": NEW_ISBN}

    @pytest.mark.parametrize("isbn", ["978-0-306-40615-7", "0-306-40615-2"])
    def test_book_can_keep_its_own_isbn(
        self, isbn: str, client: TestClient, repository: BookRepository, book_1: dict[str, Any]
    ) -> None:
        changed = {**book_1, "title": "Physics Basics 2", "isbn": isbn}

        response = client.put(f"{BOOKS}/1", json=changed)

        assert response.status_code == 200
        assert response.json() == {"bookId": 1, **changed} == saved(repository, 1)

    @pytest.mark.parametrize("isbn", ["9780306406157", "978 0 306 40615 7", "0-306-40615-2"])
    def test_adding_a_recorded_isbn_is_refused(
        self, isbn: str, client: TestClient, repository: BookRepository, book_2: dict[str, Any]
    ) -> None:
        response = client.post(BOOKS, json={**book_2, "isbn": isbn})

        assert response.status_code == 409
        assert response.json()["problems"] == DUPLICATE
        assert saved(repository, 3) is None

    def test_updating_to_another_books_isbn_is_refused(
        self, client: TestClient, repository: BookRepository, book_1: dict[str, Any], book_2: dict[str, Any]
    ) -> None:
        response = client.put(f"{BOOKS}/2", json={**book_2, "isbn": book_1["isbn"]})

        assert response.status_code == 409
        assert response.json()["problems"] == DUPLICATE
        assert saved(repository, 2) == {"bookId": 2, **book_2}

    def test_update_is_refused_when_the_isbn_is_taken_after_the_check(
        self,
        client: TestClient,
        repository: BookRepository,
        book_1: dict[str, Any],
        book_2: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(BookRepository, "find_by_isbn", lambda *_: None)

        response = client.put(f"{BOOKS}/2", json={**book_2, "isbn": book_1["isbn"]})

        assert response.status_code == 409
        assert response.json()["problems"] == DUPLICATE
        assert saved(repository, 2) == {"bookId": 2, **book_2}

    def test_incomplete_update_is_refused_and_changes_nothing(
        self, client: TestClient, repository: BookRepository, book_1: dict[str, Any], book_2: dict[str, Any]
    ) -> None:
        response = client.put(f"{BOOKS}/2", json={**book_2, "author": " ", "isbn": book_1["isbn"]})

        assert response.status_code == 400
        assert codes(response) == ["LIB-4003", "LIB-4091"]
        assert saved(repository, 2) == {"bookId": 2, **book_2}

    def test_book_with_no_copies_left_stays_in_the_list(
        self, client: TestClient, book_1: dict[str, Any]
    ) -> None:
        response = client.put(f"{BOOKS}/1", json={**book_1, "numberOfCopies": 0})

        assert response.status_code == 200
        assert response.json() == {"bookId": 1, **book_1, "numberOfCopies": 0}
        assert response.json() in client.get(BOOKS).json()["books"]

    def test_later_save_replaces_the_earlier_one(
        self, client: TestClient, repository: BookRepository, book_1: dict[str, Any]
    ) -> None:
        client.put(f"{BOOKS}/1", json={**book_1, "title": "First save"})
        client.put(f"{BOOKS}/1", json={**book_1, "numberOfCopies": 7})

        assert saved(repository, 1) == {"bookId": 1, **book_1, "numberOfCopies": 7}

    @pytest.mark.parametrize("book_id", ["3", "abc"])
    def test_book_that_is_not_recorded_is_refused_before_its_details_are_checked(
        self, book_id: str, client: TestClient, repository: BookRepository, book_1: dict[str, Any]
    ) -> None:
        opened = client.get(f"{BOOKS}/{book_id}")
        updated = client.put(f"{BOOKS}/{book_id}", json={**book_1, "title": ""})

        assert (opened.status_code, updated.status_code) == (404, 404)
        assert opened.json()["problems"] == updated.json()["problems"] == NOT_RECORDED
        assert saved(repository, 3) is None
        assert saved(repository, 1) == {"bookId": 1, **book_1}


UNREADABLE = [{"code": "LIB-4000", "message": "The request can't be read", "fieldName": None}]
UNAVAILABLE = [{"code": "LIB-5031", "message": "Book records are unavailable. Try again", "fieldName": None}]
FAILED = [{"code": "LIB-5001", "message": "Something went wrong. Try again", "fieldName": None}]
JSON = {"Content-Type": "application/json"}
VALID_BODY = (
    '{"title": "New title", "author": "A", "isbn": "978-0-14-044913-6", "category": "Other", '
    '"numberOfCopies": 1}'
)


def every_operation(client: TestClient, details: dict[str, Any]) -> list[Response]:
    return [
        client.get(BOOKS),
        client.get(BOOKS, params={"searchText": "physics", "category": "Science"}),
        client.get(f"{BOOKS}/1"),
        client.post(BOOKS, json={**details, "isbn": NEW_ISBN}),
        client.put(f"{BOOKS}/1", json={**details, "title": "Changed"}),
    ]


class TestB09UnreadableRequests:
    @pytest.mark.parametrize(
        ("body", "headers"),
        [
            ('{"title": ', JSON),
            ("", JSON),
            ("[]", JSON),
            ("null", JSON),
            (VALID_BODY.replace("1}", "NaN}"), JSON),
            (VALID_BODY.replace("1}", "1e99999999999999999999}"), JSON),
            (VALID_BODY.replace("New title", "\\ud800"), JSON),
            (VALID_BODY.encode("utf-16"), JSON),
            ("[" * 100000, JSON),
            (VALID_BODY.replace("1}", '1, "colour": "red"}'), JSON),
            (VALID_BODY.replace('"A"', "7"), JSON),
            (VALID_BODY, {"Content-Type": "text/plain"}),
            (VALID_BODY, {"Content-Type": "application/json-patch+json"}),
            (VALID_BODY, {}),
        ],
        ids=lambda value: str(value)[:30],
    )
    def test_body_that_cannot_be_read_changes_nothing(
        self,
        body: str | bytes,
        headers: dict[str, str],
        client: TestClient,
        repository: BookRepository,
        book_1: dict[str, Any],
    ) -> None:
        client.post(BOOKS, json=book_1)

        for response in (
            client.post(BOOKS, content=body, headers=headers),
            client.put(f"{BOOKS}/1", content=body, headers=headers),
        ):
            assert response.status_code == 400
            assert response.json()["problems"] == UNREADABLE

        assert saved(repository, 1) == {"bookId": 1, **book_1}
        assert saved(repository, 2) is None

    @pytest.mark.parametrize("content_type", ["application/json; charset=utf-8", "Application/JSON"])
    def test_json_content_type_can_be_written_in_other_ways(
        self, content_type: str, client: TestClient
    ) -> None:
        response = client.post(BOOKS, content=VALID_BODY, headers={"Content-Type": content_type})

        assert response.status_code == 201

    @pytest.mark.parametrize(
        "query",
        [
            "pageNumber=0",
            "pageNumber=-1",
            "pageNumber=abc",
            "pageNumber=1.0",
            "pageNumber=1_0",
            "pageNumber=",
            "category=Sci-Fi",
            "category=",
            "colour=red",
            "searchtext=physics",
        ],
    )
    def test_address_that_is_not_accepted(self, query: str, client: TestClient) -> None:
        response = client.get(f"{BOOKS}?{query}")

        assert response.status_code == 400
        assert response.json()["problems"] == UNREADABLE

    @pytest.mark.parametrize("path", [f"{BOOKS}/1", BOOKS])
    def test_there_is_no_delete_operation(self, path: str, client: TestClient) -> None:
        response = client.delete(path)

        assert response.status_code == 400
        assert response.json()["problems"] == UNREADABLE


class TestB09Failures:
    @pytest.fixture(autouse=True)
    def one_book(self, client: TestClient, book_1: dict[str, Any]) -> None:
        client.post(BOOKS, json=book_1)

    def test_database_that_cannot_be_reached(
        self, client: TestClient, settings: Settings, repository: BookRepository, book_1: dict[str, Any]
    ) -> None:
        moved = settings.database_path.with_suffix(".moved")
        settings.database_path.rename(moved)

        responses = every_operation(client, book_1)

        assert [response.status_code for response in responses] == [503] * 5
        assert all(response.json()["problems"] == UNAVAILABLE for response in responses)
        assert not settings.database_path.exists()
        moved.rename(settings.database_path)
        assert saved(repository, 1) == {"bookId": 1, **book_1}
        assert saved(repository, 2) is None

    def test_file_that_is_not_a_database(
        self, client: TestClient, settings: Settings, book_1: dict[str, Any]
    ) -> None:
        settings.database_path.write_bytes(b"not a database" * 100)

        assert [response.status_code for response in every_operation(client, book_1)] == [503] * 5

    def test_database_held_by_another_save(
        self, app: FastAPI, client: TestClient, settings: Settings, book_1: dict[str, Any]
    ) -> None:
        # The real wait is 5 seconds (see BUSY_SECONDS); a short one keeps the test quick.
        app.state.book_service = BookService(BookRepository(settings.database_path, busy_seconds=0.05))
        with closing(sqlite3.connect(settings.database_path, autocommit=True)) as other_save:
            other_save.execute("BEGIN IMMEDIATE")
            response = client.post(BOOKS, json={**book_1, "isbn": NEW_ISBN})
            other_save.execute("ROLLBACK")

        assert response.status_code == 503
        assert response.json()["problems"] == UNAVAILABLE
        assert client.get(BOOKS).json()["totalMatchingBooks"] == 1

    def test_unexpected_failure_never_shows_its_cause(
        self,
        client: TestClient,
        repository: BookRepository,
        book_1: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        def fail(*_: object, **__: object) -> None:
            raise RuntimeError("the cause")

        with monkeypatch.context() as broken:
            for operation in ("add", "get", "search", "update"):
                broken.setattr(BookRepository, operation, fail)
            responses = every_operation(client, book_1)

        for response in responses:
            assert response.status_code == 500
            assert response.json()["problems"] == FAILED
            assert response.json()["correlationId"] == response.headers["X-Correlation-ID"]
            assert "cause" not in response.text
        assert saved(repository, 1) == {"bookId": 1, **book_1}
        assert saved(repository, 2) is None

    def test_book_screens_can_read_an_unexpected_failure(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(BookRepository, "search", None)

        response = client.get(BOOKS, headers={"Origin": "http://127.0.0.1:5173"})

        assert response.status_code == 500
        assert response.headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:5173"
