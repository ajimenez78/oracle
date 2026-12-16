"""Client for the Notion API. Only this module talks to Notion."""

from dataclasses import dataclass, field

import requests

from .config import Settings

NOTION_TOKEN_URL = "https://api.notion.com/v1/oauth/token"
NOTION_TIMEOUT_SECONDS = 10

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
            refresh_token=data.get("refresh_token"),
        )
    except (ValueError, KeyError) as error:
        raise NotionError("Notion sent an unexpected OAuth token response.") from error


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
