"""Tests of the ISBN rules."""

import pytest

from library_books_api.services.isbn import comparison_form


class TestB02ComparisonForm:
    @pytest.mark.parametrize(
        ("isbn", "expected"),
        [
            ("978-0-306-40615-7", "9780306406157"),
            ("978 0 306 40615 7", "9780306406157"),
            ("0-306-40615-2", "9780306406157"),
            ("0-8044-2957-X", "9780804429573"),
            ("0-8044-2957-x", "9780804429573"),
        ],
    )
    def test_valid_isbn_has_a_13_digit_form(self, isbn: str, expected: str) -> None:
        assert comparison_form(isbn) == expected

    @pytest.mark.parametrize(
        "isbn",
        [
            "978-0-306-40615-8",
            "978030640615",
            "0-306-40615-3",
            "X-306-40615-2",
            "978-0-306-40615-X",
            "97803064061570",
            "٩٧٨٠٣٠٦٤٠٦١٥٧",
            "",
        ],
    )
    def test_anything_else_is_not_valid(self, isbn: str) -> None:
        assert comparison_form(isbn) is None
