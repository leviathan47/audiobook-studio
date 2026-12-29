"""Kept so that `uvicorn backend.main:app` still works. The application lives in the sonora package."""

from sonora.api.app import create_app

app = create_app()
