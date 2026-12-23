from datetime import datetime, timedelta, timezone

from oracle_api.notion import NotionToken
from oracle_api.sessions import InMemorySessionStore, Session, create_session, hash_session_id


def make_session() -> Session:
    return Session(
        notion_access_token="test-access-token",
        workspace_id="test-workspace-id",
        bot_id="test-bot-id",
        notion_user_id="test-user-id",
        expires_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
        notion_refresh_token="test-refresh-token",
    )


def make_token() -> NotionToken:
    return NotionToken(
        access_token="test-access-token",
        workspace_id="test-workspace",
        bot_id="test-bot",
        notion_user_id="test-user-id",
        refresh_token="test-refresh-token",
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


def test_created_session_is_stored_under_the_hash_of_its_id():
    store = InMemorySessionStore()
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)

    session_id = create_session(store, make_token(), now)

    assert store.get(session_id) is None
    session = store.get(hash_session_id(session_id))
    assert store.get(session_id) is None
    assert store.get(hash_session_id(session_id)) == Session(
        notion_access_token="test-access-token",
        workspace_id="test-workspace",
        bot_id="test-bot",
        notion_user_id="test-user-id",
        expires_at=datetime(2030, 1, 8, tzinfo=timezone.utc),
        notion_refresh_token="test-refresh-token",
    )


def test_created_session_expires_after_seven_days():
    store = InMemorySessionStore()
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)

    session_id = create_session(store, make_token(), now)
    session = store.get(hash_session_id(session_id))
    assert session is not None
    assert session.expires_at == now + timedelta(days=7)


def test_each_session_gets_a_different_id():
    store = InMemorySessionStore()
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)

    session_id1 = create_session(store, make_token(), now)
    session_id2 = create_session(store, make_token(), now)

    assert session_id1 != session_id2
    assert hash_session_id(session_id1) != hash_session_id(session_id2)


def test_hash_is_stable_and_differs_from_the_id():
    session_id = "test-session-id"
    hashed = hash_session_id(session_id)

    assert hash_session_id(session_id) == hashed
    assert hashed != session_id
    
