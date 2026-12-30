"""Shared pytest fixtures. pytest loads this file automatically."""

from datetime import datetime, timezone

import pytest
from flask import Flask
from flask.testing import FlaskClient

from oracle_api import create_app
from oracle_api.config import Settings
from oracle_api.sessions import InMemorySessionStore, Session, hash_session_id
from oracle_api.structure_store import InMemoryStructureStore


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
def structure_store() -> InMemoryStructureStore:
    return InMemoryStructureStore()


@pytest.fixture
def app(
    settings: Settings,
    session_store: InMemorySessionStore,
    structure_store: InMemoryStructureStore,
) -> Flask:
    """A fresh app for each test, so tests never share state."""
    app = create_app(settings, session_store, structure_store)
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    """Sends requests to the app in memory, without starting a server."""
    return app.test_client()


@pytest.fixture
def logged_in_client(client: FlaskClient, session_store: InMemorySessionStore) -> FlaskClient:
    """A client with a valid session, as if the user had just logged in."""
    session = Session(
        notion_access_token="test-access-token",
        workspace_id="test-workspace",
        bot_id="test-bot",
        notion_user_id="test-user-id",
        expires_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
    )
    session_store.save(hash_session_id("test-session-id"), session)
    client.set_cookie("oracle_session", "test-session-id")
    return client


@pytest.fixture
def fake_aws(monkeypatch):
    """Fakes AWS in memory. A developer's own AWS settings must never reach the tests."""
    from moto import mock_aws  # Imported here because it is slow and few tests need it.

    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-south-2")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)
    monkeypatch.delenv("AWS_ENDPOINT_URL_DYNAMODB", raising=False)
    with mock_aws():
        yield
