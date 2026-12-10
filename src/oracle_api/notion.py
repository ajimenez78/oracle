"""Client for the Notion API. Only this module talks to Notion."""

from dataclasses import dataclass, field

import requests

from .config import Settings

NOTION_TOKEN_URL = "https://api.notion.com/v1/oauth/token"
NOTION_TIMEOUT_SECONDS = 10


class NotionError(Exception):
    """Notion could not complete a request: network error, timeout or error response."""


@dataclass(frozen=True)
class NotionToken:
    """What Notion gives us when the user authorizes Oracle."""

    access_token: str = field(repr=False)
    workspace_id: str
    bot_id: str
    refresh_token: str | None = field(default=None, repr=False)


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