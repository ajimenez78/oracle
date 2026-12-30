from dataclasses import replace

from oracle_api import create_app
from oracle_api.sessions import DynamoDbSessionStore, InMemorySessionStore
from oracle_api.structure_store import DynamoDbStructureStore, InMemoryStructureStore


def test_sessions_are_kept_in_memory_without_a_table(settings):
    app = create_app(settings)

    assert isinstance(app.config["SESSION_STORE"], InMemorySessionStore)


def test_sessions_are_kept_in_dynamodb_when_there_is_a_table(settings, monkeypatch):
    # Building the store does not call AWS, but boto3 needs a region.
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-south-2")
    monkeypatch.delenv("AWS_PROFILE", raising=False)

    app = create_app(replace(settings, sessions_table_name="test-sessions"))

    assert isinstance(app.config["SESSION_STORE"], DynamoDbSessionStore)


def test_structures_are_kept_in_memory_without_a_table(settings):
    app = create_app(settings)

    assert isinstance(app.config["STRUCTURE_STORE"], InMemoryStructureStore)


def test_structures_are_kept_in_dynamodb_when_there_is_a_table(settings, monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-south-2")
    monkeypatch.delenv("AWS_PROFILE", raising=False)

    app = create_app(replace(settings, structures_table_name="test-structures"))

    assert isinstance(app.config["STRUCTURE_STORE"], DynamoDbStructureStore)
