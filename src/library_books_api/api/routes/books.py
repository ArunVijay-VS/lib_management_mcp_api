"""The book operations."""

import json
import re
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from library_books_api.errors import LibraryError
from library_books_api.schemas.books import (
    Book,
    BookCategory,
    BookListResponse,
    BookRequest,
    BookResponse,
    ErrorCode,
)
from library_books_api.services.books import BookService

MAX_BOOK_ID = 2**63 - 1  # The largest 64-bit number, as in the contract.
_BOOK_ID = re.compile(r"[1-9][0-9]{0,18}")
_DETAIL_NAMES = {field.alias for field in BookRequest.model_fields.values()}

router = APIRouter()


class BookSearch(BaseModel):
    """The search in the address; any other name in it is refused."""

    model_config = ConfigDict(alias_generator=to_camel, extra="forbid")

    search_text: str = ""
    category: BookCategory | None = None
    # Kept as text so that only a plain whole number of 1 or more is accepted, not "1.0" or "1_0".
    page_number: Annotated[str, Field(pattern="^0*[1-9][0-9]{0,9}$")] = "1"


def _book_service(request: Request) -> BookService:
    service: BookService = request.app.state.book_service
    return service


def _book_id(book_id: str) -> int:
    if not _BOOK_ID.fullmatch(book_id) or int(book_id) > MAX_BOOK_ID:
        raise LibraryError(ErrorCode.BOOK_NOT_RECORDED)
    return int(book_id)


async def _sent_details(request: Request) -> dict[str, Any]:
    media_type = request.headers.get("Content-Type", "").partition(";")[0].strip().lower()
    if media_type != "application/json":
        raise LibraryError(ErrorCode.UNREADABLE_REQUEST)
    try:
        details = _read_json(await request.body())
    except (ValueError, ArithmeticError, RecursionError) as error:
        raise LibraryError(ErrorCode.UNREADABLE_REQUEST) from error
    if not isinstance(details, dict) or not details.keys() <= _DETAIL_NAMES:
        raise LibraryError(ErrorCode.UNREADABLE_REQUEST)
    return details


def _read_json(body: bytes) -> object:
    # Decimal keeps a number exactly as it was sent; a float could round it to a whole number.
    content = json.loads(body.decode("utf-8"), parse_float=Decimal, parse_constant=_refuse_constant)
    # JSON can escape half a character, which can't be stored as text; encoding it raises ValueError.
    if isinstance(content, dict):
        "".join(value for value in content.values() if isinstance(value, str)).encode("utf-8")
    return content


def _refuse_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


type Service = Annotated[BookService, Depends(_book_service)]
type BookId = Annotated[int, Depends(_book_id)]
type SentDetails = Annotated[dict[str, Any], Depends(_sent_details)]


@router.get("/books")
def list_books(search: Annotated[BookSearch, Query()], service: Service) -> BookListResponse:
    """List and search books."""
    return service.search(search.search_text, search.category, int(search.page_number))


@router.post("/books", status_code=201, response_model=BookResponse)
def add_book(sent: SentDetails, service: Service, request: Request, response: Response) -> Book:
    """Add a book."""
    book = service.add(sent)
    response.headers["Location"] = f"{request.url.path}/{book.book_id}"
    return book


@router.get("/books/{book_id}", response_model=BookResponse)
def get_book(book_id: BookId, service: Service) -> Book:
    """Get one book."""
    return service.get(book_id)


@router.put("/books/{book_id}", response_model=BookResponse)
def update_book(book_id: BookId, sent: SentDetails, service: Service) -> Book:
    """Update a book."""
    return service.update(book_id, sent)
