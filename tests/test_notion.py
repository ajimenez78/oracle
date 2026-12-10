import pytest
from flask import Flask

from oracle_api.config import Settings
from oracle_api import create_app
import base64

import pytest
import requests
import responses
from responses import matchers

from oracle_api.notion import NOTION_TOKEN_URL, NotionError, exchange_code_for_token
from oracle_api.notion import NotionToken

@pytest.fixture
def settings() -> Settings:
    """Fake settings for tests. Never real credentials."""
    return Settings(
        notion_client_id="test_client_id",
        notion_client_secret="test_client_secret",
        notion_redirect_uri="http://localhost:5000/api/auth/notion/callback",
        frontend_url="http://localhost:3000",
        environment="test",
    )


@pytest.fixture
def app(settings: Settings) -> Flask:
    """A fresh app for each test, so tests never share state."""
    app = create_app(settings)
    app.config["TESTING"] = True
    return app

TOKEN_RESPONSE = {
    "access_token": "test-access-token",
    "workspace_id": "test-workspace-id",
    "bot_id": "test-bot-id",
    "refresh_token": "test-refresh-token",
}


@responses.activate # intercepts HTTP requests for testing. Never calls the real Notion API.
def test_exchange_code_sends_credentials_and_returns_the_token(settings):
    credentials = base64.b64encode(b"test_client_id:test_client_secret").decode()
    responses.post(
        NOTION_TOKEN_URL,
        json=TOKEN_RESPONSE,
        match=[ # Ensure the request has the correct headers and JSON body
            matchers.header_matcher({"Authorization": f"Basic {credentials}"}),
            matchers.json_params_matcher(
                {
                    "grant_type": "authorization_code",
                    "code": "test-code",
                    "redirect_uri": "http://localhost:5000/api/auth/notion/callback",
                }
            ),
        ],
    )

    token = exchange_code_for_token("test-code", settings)

    assert token.access_token == "test-access-token"
    assert token.workspace_id == "test-workspace-id"
    assert token.bot_id == "test-bot-id"
    assert token.refresh_token == "test-refresh-token"


@responses.activate
def test_exchange_code_fails_when_notion_rejects_it(settings):
    responses.post(NOTION_TOKEN_URL, status=400, json={"error": "invalid_grant"})

    with pytest.raises(NotionError, match="400"):
        exchange_code_for_token("expired-code", settings)


@responses.activate
def test_exchange_code_fails_when_notion_is_unreachable(settings):
    responses.post(NOTION_TOKEN_URL, body=requests.ConnectionError("Notion is down"))

    with pytest.raises(NotionError):
        exchange_code_for_token("test-code", settings)


@responses.activate
def test_exchange_code_fails_on_an_unexpected_response(settings):
    responses.post(NOTION_TOKEN_URL, json={"unexpected": "shape"})

    with pytest.raises(NotionError):
        exchange_code_for_token("test-code", settings)


def test_token_is_hidden_from_repr():
    token = NotionToken(
        access_token="test-access-token",
        workspace_id="test-workspace-id",
        bot_id="test-bot-id",
        refresh_token="test-refresh-token",
    )

    assert "test-access-token" not in repr(token)
    assert "test-refresh-token" not in repr(token)