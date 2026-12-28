from datetime import datetime, timezone

import boto3
import pytest
from moto import mock_aws

from oracle_api.sessions import (
    DynamoDbSessionStore,
    Session,
    SessionStoreError,
    create_session,
    hash_session_id,
)
from test_sessions import make_session, make_token

TABLE_NAME = "test-sessions"


@pytest.fixture
def table(monkeypatch):
    """A fake DynamoDB table with the same key as the one in serverless.yml."""
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-south-2")
    # A developer's own AWS settings must never reach the tests.
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)
    monkeypatch.delenv("AWS_ENDPOINT_URL_DYNAMODB", raising=False)

    with mock_aws():
        yield boto3.resource("dynamodb").create_table(
            TableName=TABLE_NAME,
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": "sessionHash", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "sessionHash", "KeyType": "HASH"}],
        )


@pytest.fixture
def store(table) -> DynamoDbSessionStore:
    return DynamoDbSessionStore(TABLE_NAME)


def test_saved_session_can_be_read_back(store):
    session = make_session()

    store.save("test-hash", session)

    assert store.get("test-hash") == session


def test_session_without_refresh_token_can_be_read_back(store):
    session = Session(
        notion_access_token="test-access-token",
        workspace_id="test-workspace-id",
        bot_id="test-bot-id",
        notion_user_id="test-user-id",
        expires_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
    )

    store.save("test-hash", session)

    assert store.get("test-hash") == session


def test_session_survives_a_new_store(store):
    """A new Lambda instance creates a new store, but the table is the same."""
    store.save("test-hash", make_session())

    assert DynamoDbSessionStore(TABLE_NAME).get("test-hash") == make_session()


def test_unknown_session_returns_none(store):
    assert store.get("missing-hash") is None


def test_deleted_session_is_gone(store):
    store.save("test-hash", make_session())

    store.delete("test-hash")

    assert store.get("test-hash") is None


def test_deleting_an_unknown_session_does_not_fail(store):
    store.delete("missing-hash")


def test_failed_save_raises_session_store_error(table):
    store = DynamoDbSessionStore("missing-table")

    with pytest.raises(SessionStoreError) as error:
        store.save("test-hash", make_session())

    assert "test-access-token" not in str(error.value)


def test_expiry_is_stored_as_unix_seconds(store, table):
    """DynamoDB only deletes expired items when the TTL is a number in seconds."""
    store.save("test-hash", make_session())

    item = table.get_item(Key={"sessionHash": "test-hash"})["Item"]
    assert item["expiresAt"] == 1893456000  # 2030-01-01T00:00:00Z


def test_table_keeps_the_hash_and_never_the_session_id(store, table):
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)

    session_id = create_session(store, make_token(), now)

    items = table.scan()["Items"]
    assert [item["sessionHash"] for item in items] == [hash_session_id(session_id)]
    assert session_id not in str(items)
