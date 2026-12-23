"""Tests of the error catalog and the one error reply."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

from library_books_api.errors import LibraryError
from library_books_api.schemas.books import ErrorCode


def assert_unreadable(response: Response) -> None:
    body = response.json()
    assert response.status_code == 400
    assert set(body) == {"problems", "correlationId", "occurredAt"}
    assert body["problems"] == [
        {"code": "LIB-4000", "message": "The request can't be read", "fieldName": None}
    ]


class TestB01ErrorReply:
    @pytest.mark.parametrize("path", ["/", "/library/v1/unknown", "/docs", "/redoc", "/openapi.json"])
    def test_unknown_address_gets_the_error_reply(self, path: str, client: TestClient) -> None:
        response = client.get(path)

        assert_unreadable(response)
        assert response.json()["correlationId"] == response.headers["X-Correlation-ID"]

    def test_frameworks_own_validation_error_is_replaced(self, app: FastAPI) -> None:
        @app.get("/typed/{number}")
        def typed(number: int) -> int:
            return number

        with TestClient(app) as client:
            assert_unreadable(client.get("/typed/abc"))

    def test_time_is_in_utc(self, client: TestClient) -> None:
        occurred_at = client.get("/library/v1/unknown").json()["occurredAt"]

        assert occurred_at.endswith("Z")
        assert abs(datetime.now(UTC) - datetime.fromisoformat(occurred_at)) < timedelta(minutes=1)

    def test_problem_about_a_field_names_it(self, app: FastAPI) -> None:
        @app.get("/refused")
        def refused() -> None:
            raise LibraryError(ErrorCode.TITLE_REQUIRED)

        with TestClient(app) as client:
            assert client.get("/refused").json()["problems"] == [
                {"code": "LIB-4001", "message": "Title is required", "fieldName": "title"}
            ]


class TestB01Status:
    def test_one_problem_gives_its_own_status(self) -> None:
        assert LibraryError(ErrorCode.DUPLICATE_ISBN).status == 409

    def test_mixed_problems_give_400(self) -> None:
        assert LibraryError(ErrorCode.TITLE_REQUIRED, ErrorCode.DUPLICATE_ISBN).status == 400
