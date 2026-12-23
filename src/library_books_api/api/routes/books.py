"""The book operations."""

import json
import re
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response

from library_books_api.errors import LibraryError
from library_books_api.schemas.books import Book, BookCategory, BookListResponse, BookResponse, ErrorCode
from library_books_api.services.books import BookService

MAX_BOOK_ID = 2**63 - 1  # The largest 64-bit number, as in the contract.
_BOOK_ID = re.compile(r"[1-9][0-9]{0,18}")

router = APIRouter()


def _book_service(request: Request) -> BookService:
    service: BookService = request.app.state.book_service
    return service


def _book_id(book_id: str) -> int:
    if not _BOOK_ID.fullmatch(book_id) or int(book_id) > MAX_BOOK_ID:
        raise LibraryError(ErrorCode.BOOK_NOT_RECORDED)
    return int(book_id)


async def _sent_details(request: Request) -> dict[str, Any]:
    # Decimal keeps a number exactly as it was sent; a float could round it to a whole number.
    details: dict[str, Any] = json.loads(await request.body(), parse_float=Decimal)
    return details


type Service = Annotated[BookService, Depends(_book_service)]
type BookId = Annotated[int, Depends(_book_id)]
type SentDetails = Annotated[dict[str, Any], Depends(_sent_details)]


@router.get("/books")
def list_books(
    service: Service,
    search_text: Annotated[str, Query(alias="searchText")] = "",
    category: BookCategory | None = None,
    # Kept as text so that only a plain whole number of 1 or more is accepted, not "1.0" or "1_0".
    page_number: Annotated[str, Query(alias="pageNumber", pattern="^0*[1-9][0-9]{0,9}$")] = "1",
) -> BookListResponse:
    """List and search books."""
    return service.search(search_text, category, int(page_number))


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
