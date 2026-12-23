"""The `books` table and its data access."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from library_books_api.errors import BooksUnavailableError
from library_books_api.schemas.books import MAX_COPIES, MAX_TEXT_LENGTH, Book, BookCategory, BookRequest
from library_books_api.services.isbn import comparison_form, without_separators

BUSY_SECONDS = 5.0

_CATEGORIES = ", ".join(f"'{category}'" for category in BookCategory)
_CREATE_TABLE = f"""
CREATE TABLE IF NOT EXISTS books (
    bookId            INTEGER PRIMARY KEY AUTOINCREMENT,
    title             TEXT    NOT NULL CHECK (length(title) <= {MAX_TEXT_LENGTH}),
    titleForSearch    TEXT    NOT NULL,
    author            TEXT    NOT NULL CHECK (length(author) <= {MAX_TEXT_LENGTH}),
    authorForSearch   TEXT    NOT NULL,
    isbn              TEXT    NOT NULL,
    isbnForSearch     TEXT    NOT NULL,
    isbnForComparison TEXT    NOT NULL UNIQUE,
    category          TEXT    NOT NULL CHECK (category IN ({_CATEGORIES})),
    numberOfCopies    INTEGER NOT NULL CHECK (numberOfCopies BETWEEN 0 AND {MAX_COPIES}),
    createdAt         TEXT    NOT NULL,
    updatedAt         TEXT    NOT NULL
)
"""
_CREATE_TITLE_INDEX = "CREATE INDEX IF NOT EXISTS booksByTitle ON books (titleForSearch, bookId)"
_BOOK_COLUMNS = "bookId, title, author, isbn, category, numberOfCopies"
# instr matches every character literally, so % and _ are not wildcards.
_MATCHING = """
WHERE (:text = ''
       OR instr(titleForSearch, :text) > 0
       OR instr(authorForSearch, :text) > 0
       OR (:isbn <> '' AND instr(isbnForSearch, :isbn) > 0))
  AND (:category IS NULL OR category = :category)
"""
_INSERT = """
INSERT INTO books (title, titleForSearch, author, authorForSearch, isbn, isbnForSearch, isbnForComparison,
                   category, numberOfCopies, updatedAt, createdAt)
VALUES (:title, :titleForSearch, :author, :authorForSearch, :isbn, :isbnForSearch, :isbnForComparison,
        :category, :numberOfCopies, :savedAt, :savedAt)
"""
_UPDATE = """
UPDATE books
SET title = :title, titleForSearch = :titleForSearch, author = :author, authorForSearch = :authorForSearch,
    isbn = :isbn, isbnForSearch = :isbnForSearch, isbnForComparison = :isbnForComparison,
    category = :category, numberOfCopies = :numberOfCopies, updatedAt = :savedAt
WHERE bookId = :bookId
"""


class DuplicateIsbnError(Exception):
    """Another recorded book has this ISBN."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


class BookRepository:
    """Reads and saves books in one SQLite file. Books are never deleted (BR-05)."""

    def __init__(
        self, path: Path, busy_seconds: float = BUSY_SECONDS, now: Callable[[], datetime] = _utc_now
    ) -> None:
        self._path = path
        self._busy_seconds = busy_seconds
        self._now = now

    def prepare(self) -> None:
        """Create the file and the table if they don't exist yet."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction("BEGIN IMMEDIATE", mode="rwc") as connection:
            connection.execute(_CREATE_TABLE)
            connection.execute(_CREATE_TITLE_INDEX)

    def add(self, details: BookRequest) -> Book:
        """Save a new book, or raise DuplicateIsbnError."""
        with self._save() as connection:
            book_id = connection.execute(_INSERT, self._values(details)).lastrowid
        return Book.model_validate({"book_id": book_id, **details.model_dump()})

    def get(self, book_id: int) -> Book | None:
        """Return one book, or None if it is not recorded."""
        with self._transaction("BEGIN") as connection:
            return self._read(connection, book_id)

    def find_by_isbn(self, isbn_form: str) -> int | None:
        """Return the bookId of the book with this 13-digit ISBN, or None."""
        with self._transaction("BEGIN") as connection:
            row = connection.execute(
                "SELECT bookId FROM books WHERE isbnForComparison = ?", (isbn_form,)
            ).fetchone()
        return row["bookId"] if row else None

    def search(
        self, text: str, category: BookCategory | None, limit: int, offset: int
    ) -> tuple[list[Book], int]:
        """Return one page of matching books in title order, and how many match in all."""
        search = {
            "text": text.casefold(),
            "isbn": without_separators(text).casefold(),
            "category": category,
            "limit": limit,
            "offset": offset,
        }
        with self._transaction("BEGIN") as connection:
            total: int = connection.execute(f"SELECT count(*) FROM books {_MATCHING}", search).fetchone()[0]
            rows = connection.execute(
                f"SELECT {_BOOK_COLUMNS} FROM books {_MATCHING} "
                "ORDER BY titleForSearch, bookId LIMIT :limit OFFSET :offset",
                search,
            ).fetchall()
        return [Book.model_validate(dict(row)) for row in rows], total

    def update(self, book_id: int, details: BookRequest) -> Book | None:
        """Replace a book's details and return the previous ones, or None if it is not recorded."""
        with self._save() as connection:
            previous = self._read(connection, book_id)
            connection.execute(_UPDATE, {**self._values(details), "bookId": book_id})
        return previous

    @contextmanager
    def _save(self) -> Iterator[sqlite3.Connection]:
        try:
            with self._transaction("BEGIN IMMEDIATE") as connection:
                yield connection
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
                raise DuplicateIsbnError from error
            raise

    @contextmanager
    def _transaction(self, begin: str, mode: str = "rw") -> Iterator[sqlite3.Connection]:
        # Mode "rw" never creates the file: a lost database is reported, not replaced by an empty one.
        uri = f"{self._path.resolve().as_uri()}?mode={mode}"
        started_at = perf_counter()
        try:
            # Closing without a commit undoes everything in the transaction.
            with closing(
                sqlite3.connect(uri, uri=True, timeout=self._busy_seconds, autocommit=True)
            ) as connection:
                connection.row_factory = sqlite3.Row
                connection.execute(begin)
                yield connection
                connection.execute("COMMIT")
        except sqlite3.DatabaseError as error:
            # The other kinds of DatabaseError are a refused row or a mistake in this code.
            if type(error) not in (sqlite3.OperationalError, sqlite3.DatabaseError):
                raise
            duration_ms = round((perf_counter() - started_at) * 1000)
            raise BooksUnavailableError(str(error), duration_ms) from error

    @staticmethod
    def _read(connection: sqlite3.Connection, book_id: int) -> Book | None:
        row = connection.execute(f"SELECT {_BOOK_COLUMNS} FROM books WHERE bookId = ?", (book_id,)).fetchone()
        return Book.model_validate(dict(row)) if row else None

    def _values(self, details: BookRequest) -> dict[str, str | int | None]:
        return {
            "title": details.title,
            "titleForSearch": details.title.casefold(),
            "author": details.author,
            "authorForSearch": details.author.casefold(),
            "isbn": details.isbn,
            "isbnForSearch": without_separators(details.isbn).casefold(),
            "isbnForComparison": comparison_form(details.isbn),
            "category": details.category.value,
            "numberOfCopies": details.number_of_copies,
            "savedAt": self._now().isoformat(),
        }
