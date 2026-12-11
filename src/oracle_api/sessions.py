"""User sessions: which Notion token belongs to each logged-in user."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class Session:
    """What the server remembers about a logged-in user."""

    notion_access_token: str = field(repr=False)
    workspace_id: str
    bot_id: str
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
