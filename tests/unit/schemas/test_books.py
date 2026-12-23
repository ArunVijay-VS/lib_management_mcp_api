"""Tests that the types accept the contract's examples."""

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from library_books_api.schemas.books import (
    Book,
    BookCategory,
    BookListResponse,
    BookRequest,
    BookResponse,
    ErrorCode,
    ErrorResponse,
    ProblemDetail,
)

DETAILS = {
    "title": "Physics Basics",
    "author": "Author 1",
    "isbn": "978-0-306-40615-7",
    "category": "Science",
    "numberOfCopies": 5,
}
BOOK = {"bookId": 1, **DETAILS}
PROBLEM = {"code": "LIB-4001", "message": "Title is required", "fieldName": "title"}
UNREADABLE = {"code": "LIB-4000", "message": "The request can't be read", "fieldName": None}
CODES = [*range(4000, 4010), *range(40010, 40013), 4041, 4091, 5001, 5031]


class TestB01ContractTypes:
    @pytest.mark.parametrize(
        ("contract_type", "example"),
        [
            (BookRequest, DETAILS),
            (Book, BOOK),
            (BookResponse, BOOK),
            (
                BookListResponse,
                {"books": [BOOK], "pageNumber": 1, "totalPages": 1, "totalMatchingBooks": 1},
            ),
            (BookListResponse, {"books": [], "pageNumber": 1, "totalPages": 0, "totalMatchingBooks": 0}),
            (ProblemDetail, PROBLEM),
            (
                ErrorResponse,
                {
                    "problems": [PROBLEM, UNREADABLE],
                    "correlationId": "3f2b6c1e-9a4d-4e2b-8c71-1d2e3f4a5b6c",
                    "occurredAt": "2026-12-22T10:15:30Z",
                },
            ),
        ],
    )
    def test_example_is_accepted_and_written_back_unchanged(
        self, contract_type: type[BaseModel], example: dict[str, Any]
    ) -> None:
        assert contract_type.model_validate(example).model_dump(mode="json", by_alias=True) == example

    @pytest.mark.parametrize("contract_type", [BookRequest, Book, BookResponse])
    def test_unknown_field_is_not_accepted(self, contract_type: type[BaseModel]) -> None:
        with pytest.raises(ValidationError, match="colour"):
            contract_type.model_validate({**BOOK, "colour": "red"})

    def test_categories_are_the_fixed_list(self) -> None:
        assert [category.value for category in BookCategory] == [
            "Fiction",
            "Non-Fiction",
            "Science",
            "Technology",
            "History",
            "Biography",
            "Children",
            "Reference",
            "Other",
        ]

    def test_error_codes_are_the_contracts(self) -> None:
        assert [code.value for code in ErrorCode] == [f"LIB-{number}" for number in CODES]
