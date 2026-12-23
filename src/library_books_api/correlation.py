"""The ID that traces one request through its reply and the log."""

import re
from contextvars import ContextVar
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

CORRELATION_HEADER = "X-Correlation-ID"
_UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)

correlation_id: ContextVar[str] = ContextVar("correlation_id")


class CorrelationMiddleware:
    """Takes the ID from the request, or creates one, and returns it on every response."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        sent_id = Headers(scope=scope).get(CORRELATION_HEADER, "")
        request_id = sent_id if _UUID.fullmatch(sent_id) else str(uuid4())

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[CORRELATION_HEADER] = request_id
            await send(message)

        token = correlation_id.set(request_id)
        try:
            await self._app(scope, receive, send_with_id)
        finally:
            correlation_id.reset(token)
