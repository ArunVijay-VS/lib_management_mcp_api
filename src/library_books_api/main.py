"""Entry point: wires the application together."""

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from library_books_api.config import Settings
from library_books_api.correlation import CORRELATION_HEADER, CorrelationMiddleware
from library_books_api.errors import add_error_handlers


def create_app(settings: Settings) -> FastAPI:
    """Build the application."""
    app = FastAPI(title="Library Books API", openapi_url=None, redirect_slashes=False)
    add_error_handlers(app)

    # The last one added runs first, so every response carries the correlation ID.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.allowed_origin],
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", CORRELATION_HEADER],
    )
    app.add_middleware(CorrelationMiddleware)
    return app


def run() -> None:
    """Serve the API on this computer."""
    settings = Settings()
    # The access log would print search text, which must never be logged.
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, access_log=False)
