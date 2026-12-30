import base64

import pytest
import requests
import responses
from responses import matchers

from oracle_api.notion import (
    NOTION_API_URL,
    NOTION_RETRY,
    NOTION_TOKEN_URL,
    NOTION_VERSION,
    NotionError,
    NotionPage,
    NotionPageContent,
    NotionToken,
    exchange_code_for_token,
    get_page,
    get_page_markdown,
    list_pages,
    read_parent,
    read_title,
    to_notion_page,
)

SEARCH_URL = f"{NOTION_API_URL}/search"
SEARCH_BODY = {"filter": {"property": "object", "value": "page"}, "page_size": 100}

TOKEN_RESPONSE = {
    "access_token": "test-access-token",
    "workspace_id": "test-workspace-id",
    "bot_id": "test-bot-id",
    "refresh_token": "test-refresh-token",
    "owner": {"type": "user", "user": {"object": "user", "id": "test-user-id"}},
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
    assert token.notion_user_id == "test-user-id"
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


@responses.activate
def test_exchange_code_fails_when_the_owner_is_not_a_user(settings):
    owner = {"type": "workspace", "workspace": True}
    responses.post(NOTION_TOKEN_URL, json={**TOKEN_RESPONSE, "owner": owner})

    with pytest.raises(NotionError):
        exchange_code_for_token("test-code", settings)


def test_token_is_hidden_from_repr():
    token = NotionToken(
        access_token="test-access-token",
        workspace_id="test-workspace-id",
        bot_id="test-bot-id",
        notion_user_id="test-user-id",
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


def search_response(items: list[dict], next_cursor: str | None = None) -> dict:
    """A /v1/search response as Notion returns it."""
    return {"results": items, "next_cursor": next_cursor, "has_more": next_cursor is not None}


@responses.activate
def test_list_pages_sends_the_token_and_returns_the_pages():
    responses.post(
        SEARCH_URL,
        json=search_response([make_page_item()], next_cursor="cursor-2"),
        match=[
            matchers.header_matcher(
                {"Authorization": "Bearer test-access-token", "Notion-Version": NOTION_VERSION}
            ),
            matchers.json_params_matcher(SEARCH_BODY),
        ],
    )

    page_list = list_pages("test-access-token")

    assert [page.id for page in page_list.pages] == ["page-1"]
    assert page_list.next_cursor == "cursor-2"


@responses.activate
def test_list_pages_sends_the_cursor_as_start_cursor():
    responses.post(
        SEARCH_URL,
        json=search_response([]),
        match=[matchers.json_params_matcher({**SEARCH_BODY, "start_cursor": "cursor-2"})],
    )

    page_list = list_pages("test-access-token", cursor="cursor-2")

    assert page_list.pages == []
    assert page_list.next_cursor is None


@responses.activate
def test_list_pages_fails_when_notion_rejects_it():
    responses.post(SEARCH_URL, status=401, json={"code": "unauthorized"})

    with pytest.raises(NotionError, match="401"):
        list_pages("revoked-access-token")


@responses.activate
def test_list_pages_fails_when_notion_is_unreachable():
    responses.post(SEARCH_URL, body=requests.ConnectionError("Notion is down"))

    with pytest.raises(NotionError):
        list_pages("test-access-token")


@responses.activate
def test_list_pages_fails_on_an_unexpected_response():
    responses.post(SEARCH_URL, json={"unexpected": "shape"})

    with pytest.raises(NotionError):
        list_pages("test-access-token")


@responses.activate
def test_list_pages_skips_pages_with_an_unknown_parent():
    responses.post(
        SEARCH_URL,
        json=search_response(
            [
                make_page_item(),
                make_page_item(id="page-2", parent={"type": "agent_id", "agent_id": "a-1"}),
            ]
        ),
    )

    page_list = list_pages("test-access-token")

    assert [page.id for page in page_list.pages] == ["page-1"]


@responses.activate
def test_list_pages_retries_when_notion_is_rate_limited():
    responses.post(SEARCH_URL, status=429, headers={"Retry-After": "1"}, json={"code": "rate_limited"})
    responses.post(SEARCH_URL, json=search_response([make_page_item()]))

    page_list = list_pages("test-access-token")

    assert [page.id for page in page_list.pages] == ["page-1"]
    assert len(responses.calls) == 2


@responses.activate
def test_list_pages_retries_when_notion_fails_temporarily():
    responses.post(SEARCH_URL, status=503)
    responses.post(SEARCH_URL, json=search_response([make_page_item()]))

    page_list = list_pages("test-access-token")

    assert [page.id for page in page_list.pages] == ["page-1"]
    assert len(responses.calls) == 2


@responses.activate
def test_list_pages_gives_up_after_three_attempts():
    for _ in range(3):
        responses.post(SEARCH_URL, status=500)

    with pytest.raises(NotionError, match="500"):
        list_pages("test-access-token")

    assert len(responses.calls) == 3


@responses.activate
def test_list_pages_does_not_retry_client_errors():
    responses.post(SEARCH_URL, status=400, json={"code": "validation_error"})

    with pytest.raises(NotionError, match="400"):
        list_pages("test-access-token")

    assert len(responses.calls) == 1


def test_long_retry_after_is_capped():
    assert NOTION_RETRY.parse_retry_after("60") == 5


@responses.activate
def test_exchange_code_is_not_retried(settings):
    responses.post(NOTION_TOKEN_URL, status=500)
    responses.post(NOTION_TOKEN_URL, json=TOKEN_RESPONSE)

    with pytest.raises(NotionError, match="500"):
        exchange_code_for_token("test-code", settings)

    assert len(responses.calls) == 1


MARKDOWN_URL = f"{NOTION_API_URL}/pages/page-1/markdown"


def markdown_response(markdown: str, truncated: bool = False) -> dict:
    """A /v1/pages/{id}/markdown response as Notion returns it."""
    return {
        "object": "page_markdown",
        "id": "page-1",
        "markdown": markdown,
        "truncated": truncated,
        "unknown_block_ids": [],
    }


@responses.activate
def test_get_page_markdown_sends_the_token_and_returns_the_content():
    responses.get(
        MARKDOWN_URL,
        json=markdown_response("# Plan\n\nCorrer 3 días por semana."),
        match=[
            matchers.header_matcher(
                {"Authorization": "Bearer test-access-token", "Notion-Version": NOTION_VERSION}
            ),
        ],
    )

    content = get_page_markdown("test-access-token", "page-1")

    assert content == NotionPageContent(
        page_id="page-1",
        markdown="# Plan\n\nCorrer 3 días por semana.",
        truncated=False,
    )


@responses.activate
def test_get_page_markdown_keeps_the_truncated_flag():
    responses.get(MARKDOWN_URL, json=markdown_response("Muy largo...", truncated=True))

    content = get_page_markdown("test-access-token", "page-1")

    assert content.truncated is True


@responses.activate
def test_get_page_markdown_retries_temporary_failures():
    responses.get(MARKDOWN_URL, status=503)
    responses.get(MARKDOWN_URL, json=markdown_response("Contenido"))

    content = get_page_markdown("test-access-token", "page-1")

    assert content.markdown == "Contenido"
    assert len(responses.calls) == 2


@responses.activate
def test_get_page_markdown_fails_when_the_page_is_not_shared():
    responses.get(MARKDOWN_URL, status=404, json={"code": "object_not_found"})

    with pytest.raises(NotionError, match="404"):
        get_page_markdown("test-access-token", "page-1")

    assert len(responses.calls) == 1


@responses.activate
def test_get_page_markdown_fails_on_an_unexpected_response():
    responses.get(MARKDOWN_URL, json={"unexpected": "shape"})

    with pytest.raises(NotionError):
        get_page_markdown("test-access-token", "page-1")


def test_page_content_is_hidden_from_repr():
    content = NotionPageContent(page_id="page-1", markdown="Texto privado", truncated=False)

    assert "Texto privado" not in repr(content)


PAGE_URL = f"{NOTION_API_URL}/pages/page-1"


@responses.activate
def test_get_page_sends_the_token_and_returns_the_page():
    responses.get(
        PAGE_URL,
        json=make_page_item(in_trash=False),
        match=[
            matchers.header_matcher(
                {"Authorization": "Bearer test-access-token", "Notion-Version": NOTION_VERSION}
            ),
        ],
    )

    page = get_page("test-access-token", "page-1")

    assert page == to_notion_page(make_page_item())


@responses.activate
def test_get_page_returns_none_when_it_is_missing_or_not_shared():
    responses.get(PAGE_URL, status=404, json={"code": "object_not_found"})

    assert get_page("test-access-token", "page-1") is None
    assert len(responses.calls) == 1


@responses.activate
def test_get_page_returns_none_when_it_is_in_the_trash():
    responses.get(PAGE_URL, json=make_page_item(in_trash=True))

    assert get_page("test-access-token", "page-1") is None


@responses.activate
def test_get_page_fails_when_notion_rejects_it():
    """A failure is not a missing page: the user must not confirm the category again."""
    responses.get(PAGE_URL, status=403)

    with pytest.raises(NotionError, match="403"):
        get_page("test-access-token", "page-1")


@responses.activate
def test_get_page_fails_when_notion_is_unreachable():
    responses.get(PAGE_URL, body=requests.ConnectionError("Notion is down"))

    with pytest.raises(NotionError):
        get_page("test-access-token", "page-1")


@responses.activate
def test_get_page_fails_on_an_unexpected_response():
    responses.get(PAGE_URL, json={"unexpected": "shape"})

    with pytest.raises(NotionError):
        get_page("test-access-token", "page-1")
