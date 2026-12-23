"""Entry point: wires the application together."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Build the application."""
    return FastAPI(title="Library Books API", openapi_url=None)
