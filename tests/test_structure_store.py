import boto3
import pytest

from oracle_api.structure_store import DynamoDbStructureStore, InMemoryStructureStore

TABLE_NAME = "test-structures"
PAGE_IDS = {"projects": "page-200", "areas": "page-300"}


@pytest.fixture
def table(fake_aws):
    """A fake DynamoDB table with the same key as the one in serverless.yml."""
    return boto3.resource("dynamodb").create_table(
        TableName=TABLE_NAME,
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "workspaceId", "AttributeType": "S"},
            {"AttributeName": "notionUserId", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "workspaceId", "KeyType": "HASH"},
            {"AttributeName": "notionUserId", "KeyType": "RANGE"},
        ],
    )


@pytest.fixture(params=["memory", "dynamodb"])
def store(request):
    """Every test that uses it runs twice: both stores must behave the same."""
    if request.param == "memory":
        return InMemoryStructureStore()
    request.getfixturevalue("table")
    return DynamoDbStructureStore(TABLE_NAME)


def test_user_without_structure_has_no_pages(store):
    assert store.get("workspace-1", "user-1") == {}


def test_saved_structure_can_be_read_back(store):
    store.save("workspace-1", "user-1", PAGE_IDS)

    assert store.get("workspace-1", "user-1") == PAGE_IDS


def test_saving_again_replaces_the_structure(store):
    store.save("workspace-1", "user-1", PAGE_IDS)

    store.save("workspace-1", "user-1", {"projects": "page-999"})

    assert store.get("workspace-1", "user-1") == {"projects": "page-999"}


def test_each_user_and_workspace_has_its_own_structure(store):
    store.save("workspace-1", "user-1", PAGE_IDS)

    assert store.get("workspace-1", "user-2") == {}
    assert store.get("workspace-2", "user-1") == {}


def test_changing_the_returned_pages_does_not_change_the_store(store):
    store.save("workspace-1", "user-1", PAGE_IDS)

    store.get("workspace-1", "user-1")["projects"] = "page-999"

    assert store.get("workspace-1", "user-1") == PAGE_IDS
