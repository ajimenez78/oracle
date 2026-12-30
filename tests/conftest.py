"""Shared pytest fixtures. pytest loads this file automatically."""

import pytest
from flask import Flask
from flask.testing import FlaskClient

from oracle_api import create_app
from oracle_api.config import Settings
from oracle_api.sessions import InMemorySessionStore


@pytest.fixture
def settings() -> Settings:
    return Settings(
        notion_client_id="test_client_id",
        notion_client_secret="test_client_secret",
        notion_redirect_uri="http://localhost:5000/api/auth/notion/callback",
        frontend_url="http://localhost:3000",
        openai_api_key="test_openai_key",
        environment="test",
    )


@pytest.fixture
def session_store() -> InMemorySessionStore:
    return InMemorySessionStore()


@pytest.fixture
def app(settings: Settings, session_store: InMemorySessionStore) -> Flask:
    """A fresh app for each test, so tests never share state."""
    app = create_app(settings, session_store)
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    """Sends requests to the app in memory, without starting a server."""
    return app.test_client()
