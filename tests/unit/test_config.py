"""Tests of the settings."""

import pytest
from pydantic import ValidationError

from library_books_api.config import Settings


@pytest.fixture(autouse=True)
def no_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in Settings.model_fields:
        monkeypatch.delenv(f"LIBRARY_BOOKS_{name.upper()}", raising=False)


class TestB01Address:
    def test_default_address_is_this_computer(self) -> None:
        settings = Settings(_env_file=None)

        assert (settings.host, settings.port) == ("127.0.0.1", 8000)
        assert settings.allowed_origin == "http://127.0.0.1:5173"

    @pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.10", "::"])
    def test_address_other_computers_can_reach_is_refused(
        self, host: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("LIBRARY_BOOKS_HOST", host)

        with pytest.raises(ValidationError):
            Settings(_env_file=None)
