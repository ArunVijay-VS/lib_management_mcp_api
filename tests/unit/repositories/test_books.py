"""Tests of the data access."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from library_books_api.repositories import books
from library_books_api.repositories.books import BookRepository, DuplicateIsbnError
from library_books_api.schemas.books import Book, BookCategory, BookRequest

STARTED_AT = datetime(2026, 12, 22, 10, 15, 30, tzinfo=UTC)
DETAILS = BookRequest(
    title="Physics Basics",
    author="Author 1",
    isbn="978-0-306-40615-7",
    category=BookCategory.SCIENCE,
    number_of_copies=5,
)
OTHER_ISBN = "0-8044-2957-x"


def changed(**details: Any) -> BookRequest:
    return DETAILS.model_copy(update=details)


def rows(path: Path, query: str = "SELECT * FROM books") -> list[dict[str, Any]]:
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(query)]


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "data" / "books.db"


@pytest.fixture
def repository(path: Path) -> BookRepository:
    ticks: Iterator[datetime] = (STARTED_AT + timedelta(minutes=minute) for minute in range(100))
    book_repository = BookRepository(path, now=lambda: next(ticks))
    book_repository.prepare()
    return book_repository


class TestB03Books:
    def test_saved_book_is_read_back(self, repository: BookRepository) -> None:
        added = repository.add(DETAILS)

        assert added == Book(book_id=1, **DETAILS.model_dump())
        assert repository.get(1) == added

    def test_book_that_is_not_recorded_is_not_found(self, repository: BookRepository) -> None:
        repository.add(DETAILS)

        assert repository.get(1) is not None
        assert repository.get(2) is None
        assert repository.update(2, changed(isbn=OTHER_ISBN)) is None

    def test_update_changes_the_details_and_only_the_update_time(
        self, repository: BookRepository, path: Path
    ) -> None:
        before = repository.add(DETAILS)
        added = rows(path)[0]

        previous = repository.update(1, changed(number_of_copies=0))

        updated = rows(path)[0]
        assert previous == before
        assert updated == {
            **added,
            "numberOfCopies": 0,
            "updatedAt": (STARTED_AT + timedelta(minutes=1)).isoformat(),
        }
        assert added["createdAt"] == added["updatedAt"] == STARTED_AT.isoformat()

    def test_search_and_comparison_forms_are_stored(self, repository: BookRepository, path: Path) -> None:
        repository.add(changed(title="ÉTUDES Physics", author="ΑΘΗΝΑ", isbn=OTHER_ISBN))

        row = rows(path)[0]
        assert row["isbn"] == OTHER_ISBN
        assert (row["titleForSearch"], row["authorForSearch"]) == ("études physics", "αθηνα")
        assert (row["isbnForSearch"], row["isbnForComparison"]) == ("080442957x", "9780804429573")

    def test_database_refuses_a_second_book_with_the_same_isbn(
        self, repository: BookRepository, path: Path
    ) -> None:
        repository.add(DETAILS)
        repository.add(changed(isbn=OTHER_ISBN))
        before = rows(path)

        with pytest.raises(DuplicateIsbnError):
            repository.add(changed(isbn="0-306-40615-2"))
        with pytest.raises(DuplicateIsbnError):
            repository.update(2, DETAILS)

        assert rows(path) == before

    @pytest.mark.parametrize(
        "change", ["title = NULL", "category = 'Sci-Fi'", "numberOfCopies = 10000", "numberOfCopies = -1"]
    )
    def test_table_refuses_what_a_book_cannot_hold(
        self, change: str, repository: BookRepository, path: Path
    ) -> None:
        repository.add(DETAILS)

        with closing(sqlite3.connect(path)) as connection, pytest.raises(sqlite3.IntegrityError):
            connection.execute(f"UPDATE books SET {change}")

    def test_title_order_has_an_index(self, repository: BookRepository, path: Path) -> None:
        plan = rows(path, "EXPLAIN QUERY PLAN SELECT * FROM books ORDER BY titleForSearch, bookId")

        assert "USING INDEX" in plan[0]["detail"]

    def test_recorded_books_are_kept_when_the_api_starts_again(self, repository: BookRepository) -> None:
        added = repository.add(DETAILS)

        repository.prepare()

        assert added is not None
        assert repository.get(1) == added

    def test_save_waits_up_to_5_seconds_for_another(self) -> None:
        assert books.BUSY_SECONDS == 5

    def test_there_is_no_delete(self) -> None:
        offered = {name for name in vars(BookRepository) if not name.startswith("_")}

        assert offered >= {"add", "get", "update"}
        assert not {name for name in offered if "delete" in name or "remove" in name}
        assert "DELETE" not in Path(books.__file__).read_text(encoding="utf-8").upper().split()


class TestB07ManyBooks:
    def test_right_books_are_found_among_10000(self, repository: BookRepository, path: Path) -> None:
        categories = list(BookCategory)
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.executemany(
                "INSERT INTO books (title, titleForSearch, author, authorForSearch, isbn, isbnForSearch, "
                "isbnForComparison, category, numberOfCopies, createdAt, updatedAt) "
                "VALUES (?1, lower(?1), 'Author 1', 'author 1', ?2, ?2, ?2, ?3, 1, '', '')",
                (
                    (f"Title {number:05d}", f"{number:013d}", categories[number % 9].value)
                    for number in range(9999, -1, -1)
                ),
            )

        first_page, total = repository.search("", None, limit=20, offset=0)
        found, matching = repository.search("title 09", BookCategory.FICTION, limit=20, offset=0)

        assert total == 10000
        assert [book.title for book in first_page] == [f"Title {number:05d}" for number in range(20)]
        expected = [number for number in range(9000, 10000) if number % 9 == 0]
        assert matching == len(expected)
        assert [book.title for book in found] == [f"Title {number:05d}" for number in expected[:20]]
