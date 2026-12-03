import pytest

from oracle_api.config import ConfigError, Settings, require_env


def test_environment_defaults_to_development(monkeypatch):
    monkeypatch.delenv("ORACLE_ENVIRONMENT", raising=False)

    assert Settings.from_env().environment == "development"


def test_environment_is_read_from_env(monkeypatch):
    monkeypatch.setenv("ORACLE_ENVIRONMENT", "production")

    assert Settings.from_env().environment == "production"


def test_invalid_environment_fails_at_startup(monkeypatch):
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
