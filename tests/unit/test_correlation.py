"""Tests of the correlation ID."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient

SENT_ID = "3f2b6c1e-9a4d-4e2b-8c71-1d2e3f4a5b6c"


class TestB01CorrelationId:
    def test_sent_id_comes_back_in_header_and_body(self, client: TestClient) -> None:
        response = client.get("/library/v1/unknown", headers={"X-Correlation-ID": SENT_ID})

        assert response.headers["X-Correlation-ID"] == SENT_ID
        assert response.json()["correlationId"] == SENT_ID

    def test_id_is_created_when_none_is_sent(self, client: TestClient) -> None:
        first = client.get("/library/v1/unknown").headers["X-Correlation-ID"]
        second = client.get("/library/v1/unknown").headers["X-Correlation-ID"]

        assert str(UUID(first)) == first
        assert first != second

    @pytest.mark.parametrize("sent", ["abc", "", "{3f2b6c1e-9a4d-4e2b-8c71-1d2e3f4a5b6c}"])
    def test_id_that_is_not_a_uuid_is_replaced(self, sent: str, client: TestClient) -> None:
        returned = client.get("/library/v1/unknown", headers={"X-Correlation-ID": sent}).headers[
            "X-Correlation-ID"
        ]

        assert returned != sent
        assert str(UUID(returned)) == returned
