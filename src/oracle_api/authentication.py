"""Find the session of the user who sent the current request."""

from datetime import datetime, timezone

from flask import current_app, request

from .errors import ApiError
from .sessions import SESSION_COOKIE, Session, hash_session_id

BEARER_PREFIX = "Bearer "


def require_session() -> Session:
    """Return the session of the current request, or raise a 401 ApiError."""
    session_id = read_session_id()
    if not session_id:
        raise ApiError(401, "unauthorized", "Missing session.")

    store = current_app.config["SESSION_STORE"]
    session_hash = hash_session_id(session_id)
    session = store.get(session_hash)
    if session is None:
        raise ApiError(401, "unauthorized", "Invalid or expired session.")
    if session.expires_at <= datetime.now(timezone.utc):
        store.delete(session_hash) # Although dynamoDb has TTL, it make take hours, so we check the date ourselves
        raise ApiError(401, "unauthorized", "Invalid or expired session.")
    return session


def read_session_id() -> str | None:
    """The session ID comes from the cookie or from an `Authorization: Bearer` header."""
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        return cookie
    header = request.headers.get("Authorization", "")
    if header.startswith(BEARER_PREFIX):
        return header.removeprefix(BEARER_PREFIX).strip() or None
    return None