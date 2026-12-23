"""User sessions: which Notion token belongs to each logged-in user."""

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

from .notion import NotionToken

SESSION_DURATION = timedelta(days=7)
SESSION_COOKIE = "oracle_session"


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
