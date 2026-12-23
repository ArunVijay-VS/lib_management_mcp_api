"""Settings, read from LIBRARY_BOOKS_* environment variables or a local .env file."""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting is optional and has a default."""

    model_config = SettingsConfigDict(env_prefix="LIBRARY_BOOKS_", env_file=".env", extra="ignore")

    # There is no sign-in yet, so no address that other computers can reach is allowed (BR-06).
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = 8000
    allowed_origin: str = "http://127.0.0.1:5173"
    database_path: Path = Path("data/library-books.db")
    log_path: Path = Path("logs/library-books-api.log")
