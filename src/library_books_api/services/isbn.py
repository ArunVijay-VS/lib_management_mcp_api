"""The rules for a valid ISBN and for comparing two of them."""

import re

_ISBN_10 = re.compile(r"[0-9]{9}[0-9Xx]")
_ISBN_13 = re.compile(r"[0-9]{13}")


def without_separators(text: str) -> str:
    """Remove the spaces and hyphens that an ISBN may be typed with."""
    return text.replace(" ", "").replace("-", "")


def comparison_form(isbn: str) -> str | None:
    """Return the 13-digit form, the same for every way of writing one ISBN, or None if it is not valid."""
    characters = without_separators(isbn)
    if _ISBN_13.fullmatch(characters):
        return characters if characters[12] == _isbn_13_check_digit(characters[:12]) else None
    if _ISBN_10.fullmatch(characters) and characters[9].upper() == _isbn_10_check_digit(characters[:9]):
        first_twelve = "978" + characters[:9]
        return first_twelve + _isbn_13_check_digit(first_twelve)
    return None


def _isbn_13_check_digit(first_twelve: str) -> str:
    total = sum(int(digit) * (3 if position % 2 else 1) for position, digit in enumerate(first_twelve))
    return str(-total % 10)


def _isbn_10_check_digit(first_nine: str) -> str:
    total = sum(int(digit) * (10 - position) for position, digit in enumerate(first_nine))
    check = -total % 11
    return "X" if check == 10 else str(check)
