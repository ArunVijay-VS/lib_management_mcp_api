"""The contract's types, by its names and fields."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

MAX_TEXT_LENGTH = 200
MAX_COPIES = 9999
MAX_BOOKS_ON_PAGE = 20

type FieldName = Literal["title", "author", "isbn", "category", "numberOfCopies"]
type BookText = Annotated[str, Field(min_length=1, max_length=MAX_TEXT_LENGTH)]


class BookCategory(StrEnum):
    """The fixed list of categories."""

    FICTION = "Fiction"
    NON_FICTION = "Non-Fiction"
    SCIENCE = "Science"
    TECHNOLOGY = "Technology"
    HISTORY = "History"
    BIOGRAPHY = "Biography"
    CHILDREN = "Children"
    REFERENCE = "Reference"
    OTHER = "Other"


class ErrorCode(StrEnum):
    """Permanent code for each kind of problem."""

    UNREADABLE_REQUEST = "LIB-4000"
    TITLE_REQUIRED = "LIB-4001"
    TITLE_TOO_LONG = "LIB-4002"
    AUTHOR_REQUIRED = "LIB-4003"
    AUTHOR_TOO_LONG = "LIB-4004"
    ISBN_REQUIRED = "LIB-4005"
    ISBN_NOT_VALID = "LIB-4006"
    CATEGORY_REQUIRED = "LIB-4007"
    CATEGORY_NOT_LISTED = "LIB-4008"
    COPIES_REQUIRED = "LIB-4009"
    TOO_MANY_COPIES = "LIB-40010"
    NEGATIVE_COPIES = "LIB-40011"
    COPIES_NOT_WHOLE = "LIB-40012"
    BOOK_NOT_RECORDED = "LIB-4041"
    DUPLICATE_ISBN = "LIB-4091"
    UNEXPECTED_FAILURE = "LIB-5001"
    BOOKS_UNAVAILABLE = "LIB-5031"


class ContractModel(BaseModel):
    """Written in snake_case here and in camelCase in the contract."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_alias=True,
        validate_by_name=True,
        extra="forbid",
        frozen=True,
    )


class BookRequest(ContractModel):
    """The five details of a book."""

    title: BookText
    author: BookText
    isbn: Annotated[str, Field(min_length=1)]
    category: BookCategory
    number_of_copies: Annotated[int, Field(ge=0, le=MAX_COPIES)]


class Book(ContractModel):
    """A recorded book."""

    book_id: Annotated[int, Field(ge=1)]
    title: str
    author: str
    isbn: str
    category: BookCategory
    number_of_copies: Annotated[int, Field(ge=0, le=MAX_COPIES)]


class BookResponse(Book):
    """The book that was added, updated or opened."""


class BookListResponse(ContractModel):
    """One page of matching books, and the totals for the whole search."""

    books: Annotated[list[Book], Field(max_length=MAX_BOOKS_ON_PAGE)]
    page_number: Annotated[int, Field(ge=1)]
    total_pages: Annotated[int, Field(ge=0)]
    total_matching_books: Annotated[int, Field(ge=0)]


class ProblemDetail(ContractModel):
    """One thing that is wrong."""

    code: ErrorCode
    message: str
    field_name: FieldName | None


class ErrorResponse(ContractModel):
    """Every problem found."""

    problems: Annotated[list[ProblemDetail], Field(min_length=1)]
    correlation_id: str
    occurred_at: datetime
