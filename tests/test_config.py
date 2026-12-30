import pytest

from oracle_api.config import ConfigError, Settings, require_env

@pytest.fixture
def required_env(monkeypatch):
    """Set the required variables, so tests can focus on one setting at the time"""
    monkeypatch.setenv("NOTION_CLIENT_ID", "test_client_id")
    monkeypatch.setenv("NOTION_REDIRECT_URI", "http://localhost:5000/api/auth/notion/callback")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:3000")
    monkeypatch.setenv("NOTION_CLIENT_SECRET", "test_client_secret")
    monkeypatch.setenv("OPENAI_API_KEY", "test_openai_key")


def test_environment_defaults_to_development(required_env, monkeypatch):
    monkeypatch.delenv("ORACLE_ENVIRONMENT", raising=False)

    assert Settings.from_env().environment == "development"


def test_environment_is_read_from_env(required_env, monkeypatch):
    monkeypatch.setenv("ORACLE_ENVIRONMENT", "production")

    assert Settings.from_env().environment == "production"


def test_invalid_environment_fails_at_startup(required_env, monkeypatch):
    monkeypatch.setenv("ORACLE_ENVIRONMENT", "prod")

    with pytest.raises(ConfigError, match="ORACLE_ENVIRONMENT"):
        Settings.from_env()


def test_missing_required_variable_names_the_variable(monkeypatch):
    monkeypatch.delenv("NOTION_CLIENT_ID", raising=False)

    with pytest.raises(ConfigError, match="NOTION_CLIENT_ID"):
        require_env("NOTION_CLIENT_ID")


def test_missing_frontend_url_fails_at_startup(required_env, monkeypatch):
    monkeypatch.delenv("FRONTEND_URL", raising=False)

    with pytest.raises(ConfigError, match="FRONTEND_URL"):
        Settings.from_env()


def test_required_variable_is_returned_when_set(monkeypatch):
    monkeypatch.setenv("NOTION_CLIENT_ID", "test-client-id")

    assert require_env("NOTION_CLIENT_ID") == "test-client-id"

def test_missing_notion_variable_fails_at_startup(required_env, monkeypatch):
    monkeypatch.delenv("NOTION_REDIRECT_URI")

    with pytest.raises(ConfigError, match="NOTION_REDIRECT_URI"):
        Settings.from_env()


def test_client_secret_is_hidden_from_repr(required_env):
    settings = Settings.from_env()

    assert "notion_client_secret" not in repr(settings)
    assert "test-client-secret" not in repr(settings)


def test_sessions_table_name_is_read_from_env(required_env, monkeypatch):
    monkeypatch.setenv("SESSIONS_TABLE_NAME", "test-sessions")

    assert Settings.from_env().sessions_table_name == "test-sessions"


def test_sessions_table_name_is_optional(required_env, monkeypatch):
    monkeypatch.delenv("SESSIONS_TABLE_NAME", raising=False)

    assert Settings.from_env().sessions_table_name is None


def test_empty_sessions_table_name_counts_as_missing(required_env, monkeypatch):
    monkeypatch.setenv("SESSIONS_TABLE_NAME", "")

    assert Settings.from_env().sessions_table_name is None


def test_missing_openai_key_fails_at_startup(required_env, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")

    with pytest.raises(ConfigError, match="OPENAI_API_KEY"):
        Settings.from_env()


def test_openai_key_is_hidden_from_repr(required_env):
    assert "test_openai_key" not in repr(Settings.from_env())


def test_openai_model_has_a_default(required_env, monkeypatch):
    monkeypatch.delenv("OPENAI_MODEL", raising=False)

    assert Settings.from_env().openai_model == "gpt-6-luna"


def test_openai_model_is_read_from_env(required_env, monkeypatch):
    monkeypatch.setenv("OPENAI_MODEL", "test-model")

    assert Settings.from_env().openai_model == "test-model"


def test_structures_table_name_is_read_from_env(required_env, monkeypatch):
    monkeypatch.setenv("STRUCTURES_TABLE_NAME", "test-structures")

    assert Settings.from_env().structures_table_name == "test-structures"


def test_structures_table_name_is_optional(required_env, monkeypatch):
    monkeypatch.delenv("STRUCTURES_TABLE_NAME", raising=False)

    assert Settings.from_env().structures_table_name is None
