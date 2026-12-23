from datetime import datetime, timezone

import pytest

from oracle_api.notion import NotionError, NotionPage, NotionPageList
from oracle_api.sessions import Session, hash_session_id

PAGES_URL = "/api/pages"
SESSION_ID = "test-session-id"


@pytest.fixture
def logged_in_client(client, session_store):
    """A client with a valid session, as if the user had just logged in."""
    session_store.save(
        hash_session_id(SESSION_ID),
        Session(
            notion_access_token="test-access-token",
            workspace_id="test-workspace",
            bot_id="test-bot",
            notion_user_id="test-user-id",
            expires_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
        ),
    )
    client.set_cookie("oracle_session", SESSION_ID)
    return client


@pytest.fixture
def fake_list_pages(monkeypatch):
    """Replaces the call to Notion and records the token and cursor it receives."""
    calls = []

    def fake(access_token, cursor=None):
        calls.append((access_token, cursor))
        return NotionPageList(
            pages=[
                NotionPage(
                    id="page-1",
                    title="Preparar una maratón",
                    url="https://www.notion.so/page-1",
                    parent_type="page",
                    parent_id="page-100",
                    last_edited_time="2026-12-01T10:00:00.000Z",
                ),
                NotionPage(
                    id="page-2",
                    title="",
                    url="https://www.notion.so/page-2",
                    parent_type="workspace",
                    parent_id=None,
                    last_edited_time="2026-12-02T10:00:00.000Z",
                ),
            ],
            next_cursor="cursor-2",
        )

    monkeypatch.setattr("oracle_api.routes.pages.list_pages", fake)
    return calls


def test_get_pages_returns_the_pages_in_the_contract_format(logged_in_client, fake_list_pages):
    response = logged_in_client.get(PAGES_URL)

    assert response.status_code == 200
    assert response.get_json() == {
        "pages": [
            {
                "id": "page-1",
                "title": "Preparar una maratón",
                "url": "https://www.notion.so/page-1",
                "parentType": "page",
                "parentId": "page-100",
                "lastEditedTime": "2026-12-01T10:00:00.000Z",
            },
            {
                "id": "page-2",
                "title": "",
                "url": "https://www.notion.so/page-2",
                "parentType": "workspace",
                "parentId": None,
                "lastEditedTime": "2026-12-02T10:00:00.000Z",
            },
        ],
        "nextCursor": "cursor-2",
    }
    assert fake_list_pages == [("test-access-token", None)]


def test_get_pages_passes_the_cursor_to_notion(logged_in_client, fake_list_pages):
    logged_in_client.get(f"{PAGES_URL}?cursor=cursor-2")

    assert fake_list_pages == [("test-access-token", "cursor-2")]


def test_get_pages_without_session_returns_unauthorized(client, fake_list_pages):
    response = client.get(PAGES_URL)

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "unauthorized"
    assert fake_list_pages == []


def test_get_pages_when_notion_fails_returns_notion_error(logged_in_client, monkeypatch):
    def failing_list_pages(access_token, cursor=None):
        raise NotionError("Notion rejected the page search with status 503.")

    monkeypatch.setattr("oracle_api.routes.pages.list_pages", failing_list_pages)

    response = logged_in_client.get(PAGES_URL)

    assert response.status_code == 502
    assert response.get_json()["error"]["code"] == "notion_error"
