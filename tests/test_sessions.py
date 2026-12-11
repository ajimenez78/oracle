from datetime import datetime, timezone

from oracle_api.sessions import InMemorySessionStore, Session


def make_session() -> Session:
    return Session(
        notion_access_token="test-access-token",
        workspace_id="test-workspace-id",
        bot_id="test-bot-id",
        expires_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
        notion_refresh_token="test-refresh-token",
    )


def test_saved_session_can_be_read_back():
    store = InMemorySessionStore()
    session = make_session()

    store.save("test-hash", session)

    assert store.get("test-hash") == session


def test_unknown_session_returns_none():
    store = InMemorySessionStore()

    assert store.get("missing-hash") is None


def test_deleted_session_is_gone():
    store = InMemorySessionStore()
    store.save("test-hash", make_session())

    store.delete("test-hash")

    assert store.get("test-hash") is None


def test_deleting_an_unknown_session_does_not_fail():
    store = InMemorySessionStore()

    store.delete("missing-hash")


def test_notion_tokens_are_hidden_from_repr():
    text = repr(make_session())

    assert "test-access-token" not in text
    assert "test-refresh-token" not in text
