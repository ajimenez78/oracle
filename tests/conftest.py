"""Shared pytest fixtures. pytest loads this file automatically."""

import pytest
from flask import Flask
from flask.testing import FlaskClient

from oracle_api import create_app
from oracle_api.config import Settings


@pytest.fixture
def app() -> Flask:
    """A fresh app for each test, so tests never share state."""
    app = create_app(
        Settings(
            notion_client_id="test_client_id",
            notion_redirect_uri="http://localhost:5000/api/auth/notion/callback",
            environment="test",
            frontend_url="http://localhost:3000",
            notion_client_secret="test_client_secret",
        )
    )
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    """Sends requests to the app in memory, without starting a server."""
    return app.test_client()
