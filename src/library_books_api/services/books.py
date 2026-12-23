"""The rules for adding, updating, finding and reading books."""

from collections.abc import Mapping
from math import ceil

from library_books_api.errors import CATALOG, LibraryError
from library_books_api.repositories.books import BookRepository, DuplicateIsbnError
from library_books_api.schemas.books import (
    MAX_BOOKS_ON_PAGE,
    Book,
    BookCategory,
    BookListResponse,
    BookRequest,
    ErrorCode,
)
from library_books_api.services.book_details import check_details

_FIELD_ORDER = tuple(field.alias for field in BookRequest.model_fields.values())


class BookService:
    """What the librarian can do with book records."""

    def __init__(self, repository: BookRepository) -> None:
        self._repository = repository

    def add(self, sent: Mapping[str, object]) -> Book:
        """Save a new book, or refuse it and name every problem."""
        details = self._accept(sent)
        try:
            return self._repository.add(details)
        except DuplicateIsbnError as error:
            raise LibraryError(ErrorCode.DUPLICATE_ISBN) from error

    def get(self, book_id: int) -> Book:
        """Return a recorded book, or refuse."""
        book = self._repository.get(book_id)
        if book is None:
            raise LibraryError(ErrorCode.BOOK_NOT_RECORDED)
        return book

    def search(self, search_text: str, category: BookCategory | None, page_number: int) -> BookListResponse:
        """Return one page of the books that match, in title order."""
        books, total = self._repository.search(
            search_text.strip(),
            category,
            limit=MAX_BOOKS_ON_PAGE,
            offset=(page_number - 1) * MAX_BOOKS_ON_PAGE,
        )
        return BookListResponse(
            books=books,
            page_number=page_number,
            total_pages=ceil(total / MAX_BOOKS_ON_PAGE),
            total_matching_books=total,
        )

    def _accept(self, sent: Mapping[str, object]) -> BookRequest:
        checked = check_details(sent)
        problems = list(checked.problems)
        if checked.isbn_form and self._repository.find_by_isbn(checked.isbn_form) is not None:
            problems.append(ErrorCode.DUPLICATE_ISBN)
        if checked.details is None or problems:
            raise LibraryError(*sorted(problems, key=_field_position))
        return checked.details


def _field_position(code: ErrorCode) -> int:
    return _FIELD_ORDER.index(CATALOG[code].field_name)
