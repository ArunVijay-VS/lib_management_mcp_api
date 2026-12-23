"""The error catalog, the error that code raises, and the one error reply."""

from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from library_books_api.correlation import correlation_id
from library_books_api.schemas.books import ErrorCode, ErrorResponse, FieldName, ProblemDetail


@dataclass(frozen=True)
class ErrorDefinition:
    """What the caller gets for one error code."""

    status: int
    message: str
    field_name: FieldName | None = None


CATALOG = {
    ErrorCode.UNREADABLE_REQUEST: ErrorDefinition(400, "The request can't be read"),
    ErrorCode.TITLE_REQUIRED: ErrorDefinition(400, "Title is required", "title"),
    ErrorCode.TITLE_TOO_LONG: ErrorDefinition(400, "Title can be at most 200 characters", "title"),
    ErrorCode.AUTHOR_REQUIRED: ErrorDefinition(400, "Author is required", "author"),
    ErrorCode.AUTHOR_TOO_LONG: ErrorDefinition(400, "Author can be at most 200 characters", "author"),
    ErrorCode.ISBN_REQUIRED: ErrorDefinition(400, "ISBN is required", "isbn"),
    ErrorCode.ISBN_NOT_VALID: ErrorDefinition(400, "ISBN is not valid", "isbn"),
    ErrorCode.CATEGORY_REQUIRED: ErrorDefinition(400, "Category is required", "category"),
    ErrorCode.CATEGORY_NOT_LISTED: ErrorDefinition(400, "Category must be one from the list", "category"),
    ErrorCode.COPIES_REQUIRED: ErrorDefinition(400, "Number of copies is required", "numberOfCopies"),
    ErrorCode.TOO_MANY_COPIES: ErrorDefinition(400, "Copies can be at most 9,999", "numberOfCopies"),
    ErrorCode.NEGATIVE_COPIES: ErrorDefinition(400, "Copies can't be negative", "numberOfCopies"),
    ErrorCode.COPIES_NOT_WHOLE: ErrorDefinition(400, "Copies must be a whole number", "numberOfCopies"),
    ErrorCode.BOOK_NOT_RECORDED: ErrorDefinition(404, "This book is not recorded"),
    ErrorCode.DUPLICATE_ISBN: ErrorDefinition(409, "A book with this ISBN is already recorded", "isbn"),
    ErrorCode.UNEXPECTED_FAILURE: ErrorDefinition(500, "Something went wrong. Try again"),
    ErrorCode.BOOKS_UNAVAILABLE: ErrorDefinition(503, "Book records are unavailable. Try again"),
}


class LibraryError(Exception):
    """A refusal or failure, with every problem found."""

    def __init__(self, *codes: ErrorCode) -> None:
        super().__init__(", ".join(codes))
        self.codes = codes
        statuses = {CATALOG[code].status for code in codes}
        self.status = statuses.pop() if len(statuses) == 1 else 400


def error_reply(error: LibraryError) -> JSONResponse:
    """Build the reply for an error, in the contract's one error shape."""
    body = ErrorResponse(
        problems=[
            ProblemDetail(code=code, message=CATALOG[code].message, field_name=CATALOG[code].field_name)
            for code in error.codes
        ],
        correlation_id=correlation_id.get(),
        occurred_at=datetime.now(UTC),
    )
    return JSONResponse(body.model_dump(mode="json", by_alias=True), status_code=error.status)


def add_error_handlers(app: FastAPI) -> None:
    """Answer every error with the contract's reply, never the framework's own."""

    @app.exception_handler(LibraryError)
    async def reply_to_library_error(_: Request, error: LibraryError) -> JSONResponse:
        return error_reply(error)

    @app.exception_handler(HTTPException)
    @app.exception_handler(RequestValidationError)
    async def reply_to_framework_error(_: Request, __: Exception) -> JSONResponse:
        return error_reply(LibraryError(ErrorCode.UNREADABLE_REQUEST))
