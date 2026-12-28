from urllib.parse import parse_qs, urlparse

import pytest

from oracle_api.notion import NotionError, NotionToken
from oracle_api.sessions import SessionStoreError, hash_session_id

CALLBACK_URL = "/api/auth/notion/callback"


@pytest.fixture
def fake_token_exchange(monkeypatch):
    """Replaces the call to Notion and records the codes it receives."""
    received_codes = []

    def fake_exchange(code, settings):
        received_codes.append(code)
        return NotionToken(
            access_token="test-access-token",
            workspace_id="test-workspace-id",
            bot_id="test-bot-id",
            notion_user_id="test-user-id",
        )

    # Patch the name where it is used (routes.auth), not where it is defined (notion).
    monkeypatch.setattr("oracle_api.routes.auth.exchange_code_for_token", fake_exchange)
    return received_codes


# --- GET /api/auth/notion ---


def test_start_notion_auth_redirects_to_notion(client):
    response = client.get("/api/auth/notion")

    assert response.status_code == 302

    location = urlparse(response.headers["Location"])
    assert location.scheme == "https"
    assert location.netloc == "api.notion.com"
    assert location.path == "/v1/oauth/authorize"

    query = parse_qs(location.query)
    assert query["client_id"] == ["test_client_id"]
    assert query["redirect_uri"] == ["http://localhost:5000/api/auth/notion/callback"]
    assert query["response_type"] == ["code"]
    assert query["owner"] == ["user"]


def test_start_notion_auth_stores_the_state_in_a_cookie(client):
    response = client.get("/api/auth/notion")

    query = parse_qs(urlparse(response.headers["Location"]).query)
    cookie = client.get_cookie("oracle_oauth_state")

    assert cookie is not None
    assert cookie.value == query["state"][0]
    assert cookie.http_only
    assert cookie.same_site == "Lax"


def test_start_notion_auth_creates_a_new_state_each_time(client):
    first = client.get("/api/auth/notion")
    second = client.get("/api/auth/notion")

    first_state = parse_qs(urlparse(first.headers["Location"]).query)["state"][0]
    second_state = parse_qs(urlparse(second.headers["Location"]).query)["state"][0]

    assert first_state != second_state


# --- GET /api/auth/notion/callback ---


def test_callback_with_valid_state_redirects_to_frontend(client, fake_token_exchange):
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?code=some-code&state=expected-state")

    assert response.status_code == 302
    assert response.headers["Location"] == "http://localhost:3000"
    assert fake_token_exchange == ["some-code"]


def test_callback_creates_a_session_and_sets_its_cookie(client, session_store, fake_token_exchange):
    client.set_cookie("oracle_oauth_state", "expected-state")

    client.get(f"{CALLBACK_URL}?code=some-code&state=expected-state")

    cookie = client.get_cookie("oracle_session")
    assert cookie is not None
    assert cookie.http_only
    assert cookie.same_site == "Lax"

    session = session_store.get(hash_session_id(cookie.value))
    assert session is not None
    assert session.notion_access_token == "test-access-token"


def test_callback_with_wrong_state_does_not_create_session(client, fake_token_exchange):
    client.set_cookie("oracle_oauth_state", "expected-state")

    client.get(f"{CALLBACK_URL}?code=some-code&state=forged-state")

    assert client.get_cookie("oracle_session") is None


def test_callback_with_wrong_state_redirects_with_invalid_state(client, fake_token_exchange):
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?code=some-code&state=forged-state")

    assert response.headers["Location"] == "http://localhost:3000?error=invalid_state"
    assert fake_token_exchange == []


def test_callback_without_state_cookie_redirects_with_invalid_state(client, fake_token_exchange):
    response = client.get(f"{CALLBACK_URL}?code=some-code&state=any-state")

    assert response.headers["Location"] == "http://localhost:3000?error=invalid_state"
    assert fake_token_exchange == []


def test_callback_when_user_denies_access_redirects_with_access_denied(client):
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?error=access_denied&state=expected-state")

    assert response.headers["Location"] == "http://localhost:3000?error=access_denied"


def test_callback_without_code_redirects_with_invalid_request(client):
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?state=expected-state")

    assert response.headers["Location"] == "http://localhost:3000?error=invalid_request"


def test_callback_when_notion_fails_redirects_with_notion_error(client, monkeypatch):
    def failing_exchange(code, settings):
        raise NotionError("Notion is down")

    monkeypatch.setattr("oracle_api.routes.auth.exchange_code_for_token", failing_exchange)
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?code=some-code&state=expected-state")

    assert response.headers["Location"] == "http://localhost:3000?error=notion_error"


def test_callback_when_the_session_is_not_saved_redirects_with_internal_error(
    client, session_store, fake_token_exchange, monkeypatch
):
    def failing_save(session_hash, session):
        raise SessionStoreError("DynamoDB is down")

    monkeypatch.setattr(session_store, "save", failing_save)
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?code=some-code&state=expected-state")

    assert response.status_code == 302
    assert response.headers["Location"] == "http://localhost:3000?error=internal_error"
    assert client.get_cookie("oracle_session") is None


def test_callback_deletes_the_state_cookie(client, fake_token_exchange):
    client.set_cookie("oracle_oauth_state", "expected-state")

    client.get(f"{CALLBACK_URL}?code=some-code&state=expected-state")

    assert client.get_cookie("oracle_oauth_state") is None
