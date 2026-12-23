"""Tests of the log."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from library_books_api.config import Settings
from library_books_api.repositories.books import BookRepository
from library_books_api.services.books import BookService

BOOKS = "/library/v1/books"
SENT_ID = "3f2b6c1e-9a4d-4e2b-8c71-1d2e3f4a5b6c"
MANDATORY = {
    "timestamp",
    "level",
    "correlationId",
    "service",
    "environment",
    "clientId",
    "endpoint",
    "statusCode",
    "durationMs",
    "message",
}


def entries(settings: Settings, **expected: object) -> list[dict[str, Any]]:
    """The log's entries that hold every expected value."""
    if not settings.log_path.exists():
        return []
    lines = settings.log_path.read_text(encoding="utf-8").splitlines()
    return [entry for entry in map(json.loads, lines) if expected.items() <= entry.items()]


class TestB10Requests:
    def test_request_and_response_are_logged_with_every_mandatory_field(
        self, client: TestClient, settings: Settings
    ) -> None:
        client.get(BOOKS, params={"searchText": "physics"}, headers={"X-Correlation-ID": SENT_ID})

        logged = entries(settings)
        assert [entry["message"] for entry in logged] == ["Request in", "Response out"]
        for entry in logged:
            assert entry.keys() >= MANDATORY
            assert entry["level"] == "INFO"
            assert entry["correlationId"] == SENT_ID
            assert entry["service"] == "library-books-api"
            assert entry["environment"] == "local"
            assert entry["clientId"] == "not-identified"
            assert entry["endpoint"] == "GET /library/v1/books"
            assert entry["timestamp"].endswith("+00:00")
            assert abs(datetime.now(UTC) - datetime.fromisoformat(entry["timestamp"])) < timedelta(minutes=1)
        assert (logged[0]["statusCode"], logged[0]["durationMs"]) == (None, None)
        assert logged[1]["statusCode"] == 200
        assert logged[1]["durationMs"] >= 0


class TestB10RefusalsAndFailures:
    def test_every_refused_detail_is_logged_with_its_field(
        self, client: TestClient, settings: Settings
    ) -> None:
        client.post(BOOKS, json={"title": "", "author": "A" * 201, "isbn": "1", "numberOfCopies": -1})

        logged = entries(settings, level="WARN")
        assert [(entry["code"], entry["fieldName"]) for entry in logged] == [
            ("LIB-4001", "title"),
            ("LIB-4004", "author"),
            ("LIB-4006", "isbn"),
            ("LIB-4007", "category"),
            ("LIB-40011", "numberOfCopies"),
        ]
        assert all(entry.keys() >= MANDATORY and entry["statusCode"] == 400 for entry in logged)

    def test_other_refusals_are_logged(
        self, client: TestClient, settings: Settings, book_1: dict[str, Any]
    ) -> None:
        client.post(BOOKS, json=book_1)
        client.post(BOOKS, json=book_1)
        client.get(f"{BOOKS}/99")
        client.get(BOOKS, params={"pageNumber": 0})

        logged = entries(settings, level="WARN")
        assert [(entry["code"], entry["statusCode"]) for entry in logged] == [
            ("LIB-4091", 409),
            ("LIB-4041", 404),
            ("LIB-4000", 400),
        ]
        assert all(entry.keys() >= MANDATORY for entry in logged)

    def test_unavailable_database_is_logged_with_its_cause_and_duration(
        self, app: FastAPI, client: TestClient, settings: Settings, book_1: dict[str, Any]
    ) -> None:
        app.state.book_service = BookService(BookRepository(settings.database_path, busy_seconds=0.05))
        with closing(sqlite3.connect(settings.database_path, autocommit=True)) as other_save:
            other_save.execute("BEGIN IMMEDIATE")
            client.post(BOOKS, json=book_1)
            other_save.execute("ROLLBACK")

        [entry] = entries(settings, level="ERROR")
        assert entry.keys() >= MANDATORY
        assert (entry["code"], entry["statusCode"]) == ("LIB-5031", 503)
        assert entry["cause"] == "database is locked"
        assert 40 <= entry["databaseDurationMs"] < 5000

    def test_unexpected_failure_is_logged_with_its_type_and_stack_trace(
        self, client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fail(*_: object, **__: object) -> None:
            raise RuntimeError("failed on " + "Author 2")

        monkeypatch.setattr(BookRepository, "search", fail)
        client.get(BOOKS)

        [entry] = entries(settings, level="ERROR")
        assert entry.keys() >= MANDATORY
        assert (entry["code"], entry["statusCode"]) == ("LIB-5001", 500)
        assert entry["exceptionType"] == "RuntimeError"
        assert "in fail" in entry["stackTrace"]
        assert "failed on Author 2" not in settings.log_path.read_text(encoding="utf-8")
        assert entries(settings, message="Response out")[0]["statusCode"] == 500


class TestB10Changes:
    def test_added_and_updated_books_are_logged_and_audited(
        self, client: TestClient, settings: Settings, book_1: dict[str, Any]
    ) -> None:
        client.post(BOOKS, json=book_1)
        client.put(f"{BOOKS}/1", json={**book_1, "numberOfCopies": 0})

        assert len(entries(settings, message="Book added", level="INFO", bookId=1)) == 1
        assert len(entries(settings, message="Book updated", level="INFO", bookId=1)) == 1
        audited = entries(settings, message="Audit", level="INFO", actor="librarian", bookId=1)
        assert [(entry["action"], entry["changedFields"]) for entry in audited] == [
            ("add", ["title", "author", "isbn", "category", "numberOfCopies"]),
            ("update", ["numberOfCopies"]),
        ]
        assert all(entry.keys() >= MANDATORY for entry in audited)

    def test_refused_save_is_not_audited(
        self, client: TestClient, settings: Settings, book_1: dict[str, Any]
    ) -> None:
        client.post(BOOKS, json={**book_1, "title": ""})

        assert len(entries(settings, code="LIB-4001")) == 1
        assert entries(settings, message="Audit") == []


class TestB10NeverLogged:
    def test_what_was_typed_is_not_in_the_log(
        self, client: TestClient, settings: Settings, book_2: dict[str, Any]
    ) -> None:
        client.post(BOOKS, json=book_2)
        client.get(BOOKS, params={"searchText": "Author 2"})
        client.post(BOOKS, json={**book_2, "isbn": "typed-isbn", "category": "typed-category"})
        client.post(BOOKS, content='{"title": "typed-title"', headers={"Content-Type": "application/json"})

        log = settings.log_path.read_text(encoding="utf-8")
        assert len(entries(settings, message="Request in")) == 4
        assert "Author" not in log
        assert "World History" not in log
        assert "typed" not in log
        assert "searchText" not in log
