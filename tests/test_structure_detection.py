from datetime import datetime, timezone

import pytest

from oracle_api import structure
from oracle_api.llm import AnalysisError
from oracle_api.notion import NotionError, NotionPageList
from oracle_api.sessions import Session, hash_session_id
from oracle_api.structure import MAX_PAGE_BATCHES, collect_pages
from test_structure import PAGES, make_answer

DETECT_URL = "/api/structure/detect"
SESSION_ID = "test-session-id"


@pytest.fixture
def fake_list_pages(monkeypatch):
    """Replaces the calls to Notion: returns the given batches, in order, and records the cursors."""
    batches = []
    cursors = []

    def fake(access_token, cursor=None):
        cursors.append(cursor)
        return batches.pop(0)

    monkeypatch.setattr("oracle_api.structure.list_pages", fake)
    return batches, cursors


@pytest.fixture
def fake_ask_openai(monkeypatch):
    """Replaces the call to OpenAI: returns the given answers, in order, and records the messages."""
    answers = []
    received_messages = []

    def fake(messages, schema, settings):
        received_messages.append(messages)
        return answers.pop(0)

    monkeypatch.setattr("oracle_api.structure.ask_openai", fake)
    return answers, received_messages


@pytest.fixture
def logged_in_client(client, session_store):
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


# --- collect_pages ---


def test_pages_of_every_batch_are_collected(fake_list_pages):
    batches, cursors = fake_list_pages
    batches.extend([NotionPageList(PAGES[:2], "cursor-2"), NotionPageList(PAGES[2:], None)])

    assert collect_pages("test-access-token") == (PAGES, False)
    assert cursors == [None, "cursor-2"]


def test_collection_stops_at_the_batch_limit(fake_list_pages):
    batches, cursors = fake_list_pages
    batches.extend([NotionPageList([], "more")] * (MAX_PAGE_BATCHES + 1))

    _, truncated = collect_pages("test-access-token")

    assert truncated is True
    assert len(cursors) == MAX_PAGE_BATCHES


def test_collection_stops_when_notion_is_slow(fake_list_pages, monkeypatch):
    monkeypatch.setattr(structure, "MAX_COLLECT_SECONDS", -1)
    batches, cursors = fake_list_pages
    batches.extend([NotionPageList(PAGES, "more")] * 2)

    assert collect_pages("test-access-token") == (PAGES, True)
    assert len(cursors) == 1


# --- POST /api/structure/detect ---


def test_detect_returns_the_four_categories_in_the_contract_format(
    logged_in_client, fake_list_pages, fake_ask_openai
):
    fake_list_pages[0].append(NotionPageList(PAGES, None))
    fake_ask_openai[0].append(make_answer(areas=1))

    response = logged_in_client.post(DETECT_URL)

    assert response.status_code == 200
    assert response.get_json() == {
        "truncated": False,
        "categories": [
            {"category": "projects", "status": "not_found"},
            {
                "category": "areas",
                "status": "suggested",
                "page": {
                    "id": "page-300",
                    "title": "Áreas de interés",
                    "url": "https://www.notion.so/page-300",
                },
            },
            {"category": "resources", "status": "not_found"},
            {"category": "archives", "status": "not_found"},
        ],
    }


def test_detect_without_pages_does_not_ask_the_ai(logged_in_client, fake_list_pages, fake_ask_openai):
    fake_list_pages[0].append(NotionPageList([], None))

    response = logged_in_client.post(DETECT_URL)

    assert response.status_code == 200
    assert {item["status"] for item in response.get_json()["categories"]} == {"not_found"}
    assert fake_ask_openai[1] == []


def test_detect_without_session_returns_unauthorized(client, fake_list_pages):
    response = client.post(DETECT_URL)

    assert response.status_code == 401
    assert fake_list_pages[1] == []


def test_detect_when_notion_fails_returns_notion_error(logged_in_client, monkeypatch):
    def failing_list_pages(access_token, cursor=None):
        raise NotionError("Notion is down")

    monkeypatch.setattr("oracle_api.structure.list_pages", failing_list_pages)

    response = logged_in_client.post(DETECT_URL)

    assert response.status_code == 502
    assert response.get_json()["error"]["code"] == "notion_error"


def test_detect_when_the_ai_fails_returns_analysis_failed(logged_in_client, fake_list_pages, monkeypatch):
    def failing_ask_openai(messages, schema, settings):
        raise AnalysisError("OpenAI is down")

    fake_list_pages[0].append(NotionPageList(PAGES, None))
    monkeypatch.setattr("oracle_api.structure.ask_openai", failing_ask_openai)

    response = logged_in_client.post(DETECT_URL)

    assert response.status_code == 502
    assert response.get_json()["error"]["code"] == "analysis_failed"
