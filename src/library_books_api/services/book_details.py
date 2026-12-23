"""The check that names every problem in a book's details."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from library_books_api.errors import LibraryError
from library_books_api.schemas.books import (
    MAX_COPIES,
    MAX_TEXT_LENGTH,
    BookCategory,
    BookRequest,
    ErrorCode,
)
from library_books_api.services.isbn import comparison_form


@dataclass(frozen=True)
class CheckedDetails:
    """The problems found, the 13-digit form when the ISBN is valid, and the details when all are."""

    problems: tuple[ErrorCode, ...]
    isbn_form: str | None
    details: BookRequest | None


def check_details(sent: Mapping[str, object]) -> CheckedDetails:
    """Check every detail and name at most one problem for each, in the contract's order."""
    problems: list[ErrorCode] = []

    def check[Value](checker: Callable[[object], Value], name: str) -> Value | None:
        try:
            return checker(sent.get(name))
        except LibraryError as refusal:
            if ErrorCode.UNREADABLE_REQUEST in refusal.codes:
                raise
            problems.extend(refusal.codes)
            return None

    checked = {
        "title": check(_title, "title"),
        "author": check(_author, "author"),
        "isbn": check(_isbn, "isbn"),
        "category": check(_category, "category"),
        "number_of_copies": check(_number_of_copies, "numberOfCopies"),
    }
    isbn = checked["isbn"]
    return CheckedDetails(
        problems=tuple(problems),
        isbn_form=comparison_form(isbn) if isinstance(isbn, str) else None,
        details=None if problems else BookRequest.model_validate(checked),
    )


def _is_missing(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _title(value: object) -> str:
    return _text(value, ErrorCode.TITLE_REQUIRED, ErrorCode.TITLE_TOO_LONG)


def _author(value: object) -> str:
    return _text(value, ErrorCode.AUTHOR_REQUIRED, ErrorCode.AUTHOR_TOO_LONG)


def _text(value: object, required: ErrorCode, too_long: ErrorCode) -> str:
    if _is_missing(value):
        raise LibraryError(required)
    if not isinstance(value, str):
        raise LibraryError(ErrorCode.UNREADABLE_REQUEST)
    text = value.strip()
    if len(text) > MAX_TEXT_LENGTH:
        raise LibraryError(too_long)
    return text


def _isbn(value: object) -> str:
    if _is_missing(value):
        raise LibraryError(ErrorCode.ISBN_REQUIRED)
    if not isinstance(value, str) or comparison_form(value.strip()) is None:
        raise LibraryError(ErrorCode.ISBN_NOT_VALID)
    return value.strip()


def _category(value: object) -> BookCategory:
    if _is_missing(value):
        raise LibraryError(ErrorCode.CATEGORY_REQUIRED)
    if not isinstance(value, str) or value not in set(BookCategory):
        raise LibraryError(ErrorCode.CATEGORY_NOT_LISTED)
    return BookCategory(value)


def _number_of_copies(value: object) -> int:
    if _is_missing(value):
        raise LibraryError(ErrorCode.COPIES_REQUIRED)
    # True and False count as whole numbers in Python, but not in the contract.
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        raise LibraryError(ErrorCode.COPIES_NOT_WHOLE)
    if isinstance(value, Decimal) and value != value.to_integral_value():
        raise LibraryError(ErrorCode.COPIES_NOT_WHOLE)
    if value < 0:
        raise LibraryError(ErrorCode.NEGATIVE_COPIES)
    if value > MAX_COPIES:
        raise LibraryError(ErrorCode.TOO_MANY_COPIES)
    return int(value)
