"""Client for the Notion API. Only this module talks to Notion."""

import logging
from dataclasses import dataclass, field

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import Settings

logger = logging.getLogger(__name__)

NOTION_TOKEN_URL = "https://api.notion.com/v1/oauth/token"
NOTION_TIMEOUT_SECONDS = 10
NOTION_API_URL = "https://api.notion.com/v1"
NOTION_VERSION = "2026-12-01"
NOTION_SEARCH_PAGE_SIZE = 100

# Retries for read-only calls. Three attempts must fit in the 29-second API Gateway limit:
# a long Retry-After is cut to 5 seconds and a read timeout (10 seconds) is not retried.
NOTION_RETRY = Retry(
    total=2,
    connect=1,
    read=0,
    status_forcelist=(429, 500, 502, 503, 504, 529),
    allowed_methods=frozenset({"GET", "POST"}),
    backoff_factor=0.5,
    backoff_jitter=0.5,
    backoff_max=2,
    retry_after_max=5,
    raise_on_status=False,
)

# Notion parent types and the parentType the contract uses for each one.
NOTION_PARENT_TYPES = {
    "page_id": "page",
    "database_id": "database",
    "data_source_id": "dataSource",
    "block_id": "block",
    "workspace": "workspace",
}


class NotionError(Exception):
    """Notion could not complete a request: network error, timeout or error response."""


@dataclass(frozen=True)
class NotionToken:
    """What Notion gives us when the user authorizes Oracle."""

    access_token: str = field(repr=False)
    workspace_id: str
    bot_id: str
    notion_user_id: str
    refresh_token: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class NotionPage:
    """A Notion page, reduced to what Oracle needs."""

    id: str
    title: str
    url: str
    parent_type: str
    parent_id: str | None
    last_edited_time: str


@dataclass(frozen=True)
class NotionPageList:
    """One batch of pages and the cursor to ask for the next one."""

    pages: list[NotionPage]
    next_cursor: str | None


@dataclass(frozen=True)
class NotionPageContent:
    """The content of a page as Markdown. It is real user content: never log it."""

    page_id: str
    markdown: str = field(repr=False)
    truncated: bool


def exchange_code_for_token(code: str, settings: Settings) -> NotionToken:
    """Exchange the OAuth code from the callback for a Notion access token."""
    try:
        response = requests.post(
            NOTION_TOKEN_URL,
            auth=(settings.notion_client_id, settings.notion_client_secret),
            json={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": settings.notion_redirect_uri,
            },
            timeout=NOTION_TIMEOUT_SECONDS,
        )
    except requests.RequestException as error:
        raise NotionError("Could not reach Notion to exchange the OAuth code.") from error

    if response.status_code != 200:
        raise NotionError(
            f"Notion rejected the OAuth code exchange with status {response.status_code}."
        )

    try:
        data = response.json()
        return NotionToken(
            access_token=data["access_token"],
            workspace_id=data["workspace_id"],
            bot_id=data["bot_id"],
            notion_user_id=data["owner"]["user"]["id"],
            refresh_token=data.get("refresh_token"),
        )
    except (ValueError, KeyError) as error:
        raise NotionError("Notion sent an unexpected OAuth token response.") from error


def build_notion_session() -> requests.Session:
    """A requests session that retries temporary Notion failures with NOTION_RETRY."""
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=NOTION_RETRY))
    return session


notion_session = build_notion_session()


def notion_headers(access_token: str) -> dict[str, str]:
    """Headers every call to the Notion API needs, besides the OAuth token exchange."""
    return {
        "Authorization": f"Bearer {access_token}",
        "Notion-Version": NOTION_VERSION,
    }


def list_pages(access_token: str, cursor: str | None = None) -> NotionPageList:
    """Return one batch of the pages the user shared with Oracle."""
    body = {
        "filter": {"property": "object", "value": "page"},
        "page_size": NOTION_SEARCH_PAGE_SIZE,
    }
    if cursor:
        body["start_cursor"] = cursor

    try:
        response = notion_session.post(
            f"{NOTION_API_URL}/search",
            headers=notion_headers(access_token),
            json=body,
            timeout=NOTION_TIMEOUT_SECONDS,
        )
    except requests.RequestException as error:
        raise NotionError("Could not reach Notion to list pages.") from error

    if response.status_code != 200:
        raise NotionError(f"Notion rejected the page search with status {response.status_code}.")

    try:
        data = response.json()
        results = data["results"]
        next_cursor = data["next_cursor"]
    except (ValueError, KeyError) as error:
        raise NotionError("Notion sent an unexpected page search response.") from error

    pages = []
    for item in results:
        try:
            pages.append(to_notion_page(item))
        except KeyError:
            logger.warning("Skipped a Notion page with an unexpected shape: %s", item.get("id"))
    return NotionPageList(pages=pages, next_cursor=next_cursor)


def get_page(access_token: str, page_id: str) -> NotionPage | None:
    """Return a page, or None when it was deleted or is not shared with Oracle."""
    try:
        response = notion_session.get(
            f"{NOTION_API_URL}/pages/{page_id}",
            headers=notion_headers(access_token),
            timeout=NOTION_TIMEOUT_SECONDS,
        )
    except requests.RequestException as error:
        raise NotionError("Could not reach Notion to get a page.") from error

    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise NotionError(f"Notion rejected the page request with status {response.status_code}.")

    try:
        data = response.json()
        return None if data["in_trash"] else to_notion_page(data)
    except (ValueError, KeyError) as error:
        raise NotionError("Notion sent an unexpected page response.") from error


def get_page_markdown(access_token: str, page_id: str) -> NotionPageContent:
    """Return the content of a page as Markdown (one call, no block walking)."""
    try:
        response = notion_session.get(
            f"{NOTION_API_URL}/pages/{page_id}/markdown",
            headers=notion_headers(access_token),
            timeout=NOTION_TIMEOUT_SECONDS,
        )
    except requests.RequestException as error:
        raise NotionError("Could not reach Notion to read a page.") from error

    if response.status_code != 200:
        raise NotionError(f"Notion rejected the page read with status {response.status_code}.")

    try:
        data = response.json()
        return NotionPageContent(
            page_id=page_id,
            markdown=data["markdown"],
            truncated=data["truncated"],
        )
    except (ValueError, KeyError) as error:
        raise NotionError("Notion sent an unexpected page markdown response.") from error


def to_notion_page(item: dict) -> NotionPage:
    """Build a NotionPage from a page object of the Notion API."""
    parent_type, parent_id = read_parent(item["parent"])
    return NotionPage(
        id=item["id"],
        title=read_title(item["properties"]),
        url=item["url"],
        parent_type=parent_type,
        parent_id=parent_id,
        last_edited_time=item["last_edited_time"],
    )


def read_title(properties: dict) -> str:
    """The title is the property of type "title", whatever its name, split in rich text parts."""
    for value in properties.values():
        if value["type"] == "title":
            return "".join(part["plain_text"] for part in value["title"])
    return ""


def read_parent(parent: dict) -> tuple[str, str | None]:
    """Return the contract parentType and the parent id, which Notion stores
    under a key named like its type. The workspace has no id.

    An unknown parent type raises KeyError, like any other unexpected response.
    """
    notion_type = parent["type"]
    parent_type = NOTION_PARENT_TYPES[notion_type]
    if parent_type == "workspace":
        return parent_type, None
    return parent_type, parent[notion_type]
