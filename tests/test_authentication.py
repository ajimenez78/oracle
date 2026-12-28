from datetime import datetime, timezone

import pytest

from oracle_api.authentication import require_session
from oracle_api.sessions import Session, hash_session_id


PROTECTED_URL = "/test/protected"
SESSION_ID = "test-session-id"


@pytest.fixture
def client(app):
    """Adds a route that requires a session, only for these tests."""

    @app.get(PROTECTED_URL)
    def protected():
        session = require_session()
        return {"workspaceId": session.workspace_id}

    return app.test_client()


def save_session(store, expires_at: datetime) -> None:
    store.save(
        hash_session_id(SESSION_ID),
        Session(
            notion_access_token="test-access-token",
            workspace_id="test-workspace",
            bot_id="test-bot",
            notion_user_id="test-user-id",
            expires_at=expires_at,
        ),
    )


def test_request_without_session_returns_unauthorized(client):
    response = client.get(PROTECTED_URL)

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "unauthorized"


def test_valid_session_cookie_is_accepted(client, session_store):
    save_session(session_store, datetime(2030, 1, 1, tzinfo=timezone.utc))
    client.set_cookie("oracle_session", SESSION_ID)
    response = client.get(PROTECTED_URL)

    assert response.status_code == 200
    assert response.get_json()["workspaceId"] == "test-workspace"


def test_valid_bearer_token_is_accepted(client, session_store):
    save_session(session_store, datetime(2030, 1, 1, tzinfo=timezone.utc))
    response = client.get(PROTECTED_URL, headers={"Authorization": f"Bearer {SESSION_ID}"})

    assert response.status_code == 200
    assert response.get_json()["workspaceId"] == "test-workspace"


def test_unknown_session_returns_unauthorized(client, session_store):
    response = client.get(PROTECTED_URL, headers={"Authorization": "Bearer unknown-session-id"})

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "unauthorized"


def test_expired_session_returns_unauthorized_and_is_deleted(client, session_store):
    save_session(session_store, datetime(2000, 1, 1, tzinfo=timezone.utc))
    client.set_cookie("oracle_session", SESSION_ID)
    response = client.get(PROTECTED_URL)

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "unauthorized"
    assert session_store.get(hash_session_id(SESSION_ID)) is None
