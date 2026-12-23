"""Tests of the entry point."""

from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient

from library_books_api import main
from library_books_api.config import Settings


class TestB01EntryPoint:
    def test_served_on_the_configured_address_only(
        self, settings: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        served: dict[str, Any] = {}
        monkeypatch.setattr(main, "Settings", lambda: settings)
        monkeypatch.setattr(uvicorn, "run", lambda app, **options: served.update(options))

        main.run()

        assert (served["host"], served["port"]) == ("127.0.0.1", 8000)

    @pytest.mark.parametrize("method", ["GET", "POST", "PUT"])
    def test_book_screens_get_permission(self, method: str, client: TestClient) -> None:
        response = client.options(
            "/library/v1/books",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": "Content-Type, X-Correlation-ID",
            },
        )

        assert response.status_code == 200
        assert response.headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:5173"

    def test_book_screens_can_read_a_refusal(self, client: TestClient) -> None:
        response = client.get("/library/v1/unknown", headers={"Origin": "http://127.0.0.1:5173"})

        assert response.headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:5173"

    @pytest.mark.parametrize("origin", ["http://example.com", "http://127.0.0.1:3000", "null"])
    def test_another_origin_gets_no_permission(self, origin: str, client: TestClient) -> None:
        preflight = client.options(
            "/library/v1/books", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
        )
        request = client.get("/library/v1/unknown", headers={"Origin": origin})

        assert preflight.status_code == 400
        assert "Access-Control-Allow-Origin" not in preflight.headers
        assert "Access-Control-Allow-Origin" not in request.headers
