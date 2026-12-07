import pytest

from oracle_api.config import ConfigError, Settings, require_env

@pytest.fixture
def notion_env(monkeypatch):
    """Set the required Notion variables, so tests can focus on one setting at the time"""
    monkeypatch.setenv("NOTION_CLIENT_ID", "test_client_id")
    monkeypatch.setenv("NOTION_REDIRECT_URI", "http://localhost:5000/api/auth/notion/callback")

def test_environment_defaults_to_development(notion_env, monkeypatch):
    monkeypatch.delenv("ORACLE_ENVIRONMENT", raising=False)

    assert Settings.from_env().environment == "development"


def test_environment_is_read_from_env(notion_env, monkeypatch):
    monkeypatch.setenv("ORACLE_ENVIRONMENT", "production")

    assert Settings.from_env().environment == "production"


def test_invalid_environment_fails_at_startup(notion_env, monkeypatch):
    monkeypatch.setenv("ORACLE_ENVIRONMENT", "prod")

    with pytest.raises(ConfigError, match="ORACLE_ENVIRONMENT"):
        Settings.from_env()


def test_missing_required_variable_names_the_variable(monkeypatch):
    monkeypatch.delenv("NOTION_CLIENT_ID", raising=False)

    with pytest.raises(ConfigError, match="NOTION_CLIENT_ID"):
        require_env("NOTION_CLIENT_ID")


def test_required_variable_is_returned_when_set(monkeypatch):
    monkeypatch.setenv("NOTION_CLIENT_ID", "test-client-id")

    assert require_env("NOTION_CLIENT_ID") == "test-client-id"

def test_missing_notion_variable_fails_at_startup(notion_env, monkeypatch):
    monkeypatch.delenv("NOTION_REDIRECT_URI")

    with pytest.raises(ConfigError, match="NOTION_REDIRECT_URI"):
        Settings.from_env()