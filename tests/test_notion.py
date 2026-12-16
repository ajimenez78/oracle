import base64

import pytest
import requests
import responses
from responses import matchers

from oracle_api.notion import (
    NOTION_TOKEN_URL,
    NotionError,
    NotionPage,
    NotionToken,
    exchange_code_for_token,
    read_parent,
    read_title,
    to_notion_page,
)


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


def make_page_item(**overrides) -> dict:
    """A page object as the Notion API returns it, with fake data."""
    item = {
        "object": "page",
        "id": "page-1",
        "url": "https://www.notion.so/page-1",
        "last_edited_time": "2026-12-01T10:00:00.000Z",
        "parent": {"type": "page_id", "page_id": "page-100"},
        "properties": {
            "title": {
                "type": "title",
                "title": [{"plain_text": "Preparar "}, {"plain_text": "una maratón"}],
            },
        },
    }
    item.update(overrides)
    return item


def test_page_item_becomes_a_notion_page():
    page = to_notion_page(make_page_item())

    assert page == NotionPage(
        id="page-1",
        title="Preparar una maratón",
        url="https://www.notion.so/page-1",
        parent_type="page",
        parent_id="page-100",
        last_edited_time="2026-12-01T10:00:00.000Z",
    )


def test_title_is_found_whatever_the_property_name():
    properties = {
        "Estado": {"type": "status"},
        "Nombre": {"type": "title", "title": [{"plain_text": "Tarea"}]},
    }

    assert read_title(properties) == "Tarea"


def test_page_without_title_gets_an_empty_title():
    assert read_title({}) == ""


def test_workspace_parent_has_no_id():
    assert read_parent({"type": "workspace", "workspace": True}) == ("workspace", None)


def test_data_source_parent_uses_the_data_source_id():
    parent = {"type": "data_source_id", "data_source_id": "ds-1", "database_id": "db-1"}

    assert read_parent(parent) == ("dataSource", "ds-1")


def test_unknown_parent_type_is_an_unexpected_response():
    with pytest.raises(KeyError):
        read_parent({"type": "unknown_id", "unknown_id": "x-1"})
