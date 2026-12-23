"""Tests of the book details check."""

from decimal import Decimal

import pytest

from library_books_api.errors import CATALOG, LibraryError
from library_books_api.services.book_details import check_details

VALID: dict[str, object] = {
    "title": "Physics Basics",
    "author": "Author 1",
    "isbn": "978-0-306-40615-7",
    "category": "Science",
    "numberOfCopies": 5,
}


class TestB04Accepted:
    @pytest.mark.parametrize(
        ("detail", "value"),
        [
            ("title", "T" * 200),
            ("author", "A" * 200),
            ("isbn", "978-0-306-40615-7"),
            ("isbn", "0-8044-2957-X"),
            ("category", "History"),
            ("numberOfCopies", 0),
            ("numberOfCopies", 9999),
        ],
    )
    def test_accepted(self, detail: str, value: object) -> None:
        checked = check_details({**VALID, detail: value})

        assert checked.problems == ()
        assert checked.details is not None
        assert checked.details.model_dump(mode="json", by_alias=True) == {**VALID, detail: value}

    def test_spaces_around_text_are_removed_before_its_length_is_checked(self) -> None:
        checked = check_details(
            {**VALID, "title": f"  {'T' * 200} ", "author": " Author 1 ", "isbn": " 0-306-40615-2 "}
        )

        assert checked.details is not None
        assert (checked.details.title, checked.details.author) == ("T" * 200, "Author 1")
        assert checked.details.isbn == "0-306-40615-2"
        assert checked.isbn_form == "9780306406157"

    def test_whole_number_written_with_a_decimal_point_is_whole(self) -> None:
        checked = check_details({**VALID, "numberOfCopies": Decimal("5.0")})

        assert checked.details is not None
        assert checked.details.number_of_copies == 5


class TestB04Refused:
    @pytest.mark.parametrize(
        ("detail", "value", "code"),
        [
            ("title", "T" * 201, "LIB-4002"),
            ("title", "", "LIB-4001"),
            ("title", "   ", "LIB-4001"),
            ("author", "A" * 201, "LIB-4004"),
            ("author", "", "LIB-4003"),
            ("author", "   ", "LIB-4003"),
            ("isbn", "978-0-306-40615-8", "LIB-4006"),
            ("isbn", "978030640615", "LIB-4006"),
            ("isbn", "", "LIB-4005"),
            ("isbn", 9780306406157, "LIB-4006"),
            ("category", "Sci-Fi", "LIB-4008"),
            ("category", "science", "LIB-4008"),
            ("category", 1, "LIB-4008"),
            ("category", "", "LIB-4007"),
            ("numberOfCopies", 10000, "LIB-40010"),
            ("numberOfCopies", Decimal("1e999999"), "LIB-40010"),
            ("numberOfCopies", -1, "LIB-40011"),
            ("numberOfCopies", Decimal("2.5"), "LIB-40012"),
            ("numberOfCopies", Decimal("-2.5"), "LIB-40012"),
            ("numberOfCopies", Decimal("2.00000000000000000000000000000001"), "LIB-40012"),
            ("numberOfCopies", "abc", "LIB-40012"),
            ("numberOfCopies", True, "LIB-40012"),
            ("numberOfCopies", "", "LIB-4009"),
        ],
    )
    def test_refused(self, detail: str, value: object, code: str) -> None:
        checked = check_details({**VALID, detail: value})

        assert checked.details is None
        assert checked.problems == (code,)
        assert CATALOG[checked.problems[0]].field_name == detail
        assert LibraryError(*checked.problems).status == 400

    @pytest.mark.parametrize(
        ("detail", "code"),
        [
            ("title", "LIB-4001"),
            ("author", "LIB-4003"),
            ("isbn", "LIB-4005"),
            ("category", "LIB-4007"),
            ("numberOfCopies", "LIB-4009"),
        ],
    )
    def test_left_out_and_null_are_missing(self, detail: str, code: str) -> None:
        left_out = {name: value for name, value in VALID.items() if name != detail}

        assert check_details(left_out).problems == (code,)
        assert check_details({**VALID, detail: None}).problems == (code,)

    def test_every_problem_is_named_together_in_field_order(self) -> None:
        checked = check_details(
            {
                "numberOfCopies": -1,
                "category": "Science",
                "isbn": "978-0-306-40615-8",
                "author": "A",
                "title": "",
            }
        )

        assert checked.problems == ("LIB-4001", "LIB-4006", "LIB-40011")

    def test_valid_isbn_is_known_even_when_other_details_have_problems(self) -> None:
        checked = check_details({**VALID, "author": "", "isbn": "0-306-40615-2"})

        assert checked.problems == ("LIB-4003",)
        assert checked.isbn_form == "9780306406157"

    @pytest.mark.parametrize("detail", ["title", "author"])
    def test_title_or_author_that_is_not_text_cannot_be_read(self, detail: str) -> None:
        with pytest.raises(LibraryError) as refusal:
            check_details({**VALID, detail: 123, "numberOfCopies": -1})

        assert refusal.value.codes == ("LIB-4000",)
