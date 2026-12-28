"""User sessions: which Notion token belongs to each logged-in user."""

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .notion import NotionToken

SESSION_DURATION = timedelta(days=7)
SESSION_COOKIE = "oracle_session"

# Two short attempts, so DynamoDB leaves time for Notion within the 29-second API Gateway limit.
DYNAMODB_CONFIG = Config(
    connect_timeout=1,
    read_timeout=2,
    retries={"total_max_attempts": 2, "mode": "standard"},
)


class SessionStoreError(Exception):
    """The session store could not save a session."""

    
@dataclass(frozen=True)
class Session:
    """What the server remembers about a logged-in user."""

    notion_access_token: str = field(repr=False)
    workspace_id: str
    bot_id: str
    notion_user_id: str
    expires_at: datetime
    notion_refresh_token: str | None = field(default=None, repr=False)


class SessionStore(Protocol):
    """Where sessions are kept. Routes use this, never a concrete store."""

    def save(self, session_hash: str, session: Session) -> None: ...

    def get(self, session_hash: str) -> Session | None: ...

    def delete(self, session_hash: str) -> None: ...


class InMemorySessionStore:
    """Keeps sessions in a dict. For tests and local development only.

    It does not work in Lambda: each instance has its own memory and instances
    are replaced over time, so a session saved by one is lost for the others.
    """

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def save(self, session_hash: str, session: Session) -> None:
        self._sessions[session_hash] = session

    def get(self, session_hash: str) -> Session | None:
        return self._sessions.get(session_hash)

    def delete(self, session_hash: str) -> None:
        self._sessions.pop(session_hash, None)


class DynamoDbSessionStore:
    """Keeps sessions in a DynamoDB table, shared by every Lambda instance."""

    def __init__(self, table_name: str) -> None:
        self._table = boto3.resource("dynamodb", config=DYNAMODB_CONFIG).Table(table_name)

    def save(self, session_hash: str, session: Session) -> None:
        item = {
            "sessionHash": session_hash,
            "notionAccessToken": session.notion_access_token,
            "notionRefreshToken": session.notion_refresh_token,
            "workspaceId": session.workspace_id,
            "botId": session.bot_id,
            "notionUserId": session.notion_user_id,
            "expiresAt": int(session.expires_at.timestamp()),
        }
        try:
            self._table.put_item(Item=item)
        except (BotoCoreError, ClientError) as error:
            raise SessionStoreError("Could not save the session in DynamoDB.") from error

    def get(self, session_hash: str) -> Session | None:
        response = self._table.get_item(Key={"sessionHash": session_hash}, ConsistentRead=True)
        item = response.get("Item")
        if item is None:
            return None
        return Session(
            notion_access_token=item["notionAccessToken"],
            workspace_id=item["workspaceId"],
            bot_id=item["botId"],
            notion_user_id=item["notionUserId"],
                      # DynamoDB returns numbers as Decimal.
            expires_at=datetime.fromtimestamp(int(item["expiresAt"]), tz=timezone.utc),
            notion_refresh_token=item["notionRefreshToken"],
        )

    def delete(self, session_hash: str) -> None:
        self._table.delete_item(Key={"sessionHash": session_hash})


def hash_session_id(session_id: str) -> str:
    """The store keys sessions by this hash, never by the ID the browser holds."""
    return hashlib.sha256(session_id.encode()).hexdigest()


def create_session(store: SessionStore, token: NotionToken, now: datetime) -> str:
    """Save a new session for this Notion token and return its ID for the cookie."""
    session_id = secrets.token_urlsafe(32)
    session = Session(
        notion_access_token=token.access_token,
        workspace_id=token.workspace_id,
        bot_id=token.bot_id,
        notion_user_id=token.notion_user_id,
        expires_at=now + SESSION_DURATION,
        notion_refresh_token=token.refresh_token,
    )
    store.save(hash_session_id(session_id), session)
    return session_id
