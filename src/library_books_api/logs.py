"""The log: one JSON entry a line, each with the same fields."""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from library_books_api.correlation import correlation_id

SERVICE = "library-books-api"
ENVIRONMENT = "local"
CLIENT_ID = "not-identified"  # There is no sign-in yet.
_LEVEL_NAMES = {logging.WARNING: "WARN"}

_logger = logging.getLogger("library_books_api")
_endpoint: ContextVar[str] = ContextVar("endpoint")


@contextmanager
def open_log(path: Path) -> Iterator[None]:
    """Write the log to this file, and nowhere else, until the block ends."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    _logger.addHandler(handler)
    try:
        yield
    finally:
        _logger.removeHandler(handler)
        handler.close()


def log_event(
    level: int,
    message: str,
    *,
    status_code: int | None = None,
    duration_ms: int | None = None,
    **details: object,
) -> None:
    """Add one entry. Never pass author names, search text or anything else that was typed."""
    entry = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": _LEVEL_NAMES.get(level, logging.getLevelName(level)),
        "correlationId": correlation_id.get(),
        "service": SERVICE,
        "environment": ENVIRONMENT,
        "clientId": CLIENT_ID,
        "endpoint": _endpoint.get(),
        "statusCode": status_code,
        "durationMs": duration_ms,
        "message": message,
        **details,
    }
    _logger.log(level, "%s", json.dumps(entry))


class RequestLogMiddleware:
    """Logs every request and its response, without the search text."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        status_code: int | None = None

        async def send_and_note(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        token = _endpoint.set(f"{scope['method']} {scope['path']}")
        started_at = perf_counter()
        log_event(logging.INFO, "Request in")
        try:
            await self._app(scope, receive, send_and_note)
        finally:
            duration_ms = round((perf_counter() - started_at) * 1000)
            log_event(logging.INFO, "Response out", status_code=status_code, duration_ms=duration_ms)
            _endpoint.reset(token)
