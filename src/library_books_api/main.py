"""Entry point: wires the application together."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from library_books_api.api.routes.books import router as books_router
from library_books_api.config import Settings
from library_books_api.correlation import CORRELATION_HEADER, CorrelationMiddleware
from library_books_api.errors import UnexpectedFailureMiddleware, add_error_handlers
from library_books_api.logs import RequestLogMiddleware, open_log
from library_books_api.repositories.books import BookRepository
from library_books_api.services.books import BookService

BASE_PATH = "/library/v1"


def create_app(settings: Settings) -> FastAPI:
    """Build the application."""
    repository = BookRepository(settings.database_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        with open_log(settings.log_path):
            repository.prepare()
            yield

    app = FastAPI(title="Library Books API", openapi_url=None, redirect_slashes=False, lifespan=lifespan)
    app.state.book_service = BookService(repository)
    app.include_router(books_router, prefix=BASE_PATH)
    add_error_handlers(app)

    # The last one added runs first, so every response carries the correlation ID.
    app.add_middleware(UnexpectedFailureMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.allowed_origin],
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", CORRELATION_HEADER],
    )
    app.add_middleware(RequestLogMiddleware)
    app.add_middleware(CorrelationMiddleware)
    return app


def run() -> None:
    """Serve the API on this computer."""
    settings = Settings()
    # The access log would print search text, which must never be logged.
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, access_log=False)
