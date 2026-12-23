"""The book operations."""

import json
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from library_books_api.schemas.books import Book, BookResponse
from library_books_api.services.books import BookService

router = APIRouter()


def _book_service(request: Request) -> BookService:
    service: BookService = request.app.state.book_service
    return service


async def _sent_details(request: Request) -> dict[str, Any]:
    # Decimal keeps a number exactly as it was sent; a float could round it to a whole number.
    details: dict[str, Any] = json.loads(await request.body(), parse_float=Decimal)
    return details


type Service = Annotated[BookService, Depends(_book_service)]
type SentDetails = Annotated[dict[str, Any], Depends(_sent_details)]


@router.post("/books", status_code=201, response_model=BookResponse)
def add_book(sent: SentDetails, service: Service, request: Request, response: Response) -> Book:
    """Add a book."""
    book = service.add(sent)
    response.headers["Location"] = f"{request.url.path}/{book.book_id}"
    return book
