"""Application settings, read from environment variables.

Settings are read once, when the app is created, so a missing or invalid value
fails at startup with a clear message instead of in the middle of a request.
"""

import os
from dataclasses import dataclass, field

VALID_ENVIRONMENTS = ("development", "test", "production")
DEFAULT_OPENAI_MODEL = "gpt-6-luna"  # The model used for the AI assistant. Change this to use a different model.


class ConfigError(RuntimeError):
    """A required setting is missing or has an invalid value."""


def require_env(name: str) -> str:
    """Return the value of a required environment variable.

    Raises ConfigError, naming the variable, when it is missing or empty.
    """
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Missing required environment variable: {name}")
    return value


@dataclass(frozen=True)
class Settings:
    """Settings the app needs. New settings are added here as endpoints need them."""

    notion_client_id: str
    notion_client_secret: str = field(repr=False) # Hide the secret from the repr for security reasons.
    notion_redirect_uri: str
    frontend_url: str
    openai_api_key: str = field(repr=False)  # Hide the API key from the repr for security reasons.
    openai_model: str = DEFAULT_OPENAI_MODEL
    environment: str = "development"
    sessions_table_name: str | None = None
    structures_table_name: str | None = None

    def __post_init__(self) -> None:
        if self.environment not in VALID_ENVIRONMENTS:
            raise ConfigError(
                f"Invalid ORACLE_ENVIRONMENT {self.environment!r}; "
                f"expected one of {', '.join(VALID_ENVIRONMENTS)}"
            )

    @classmethod
    def from_env(cls) -> "Settings":
        """Build the settings from the process environment."""
        return cls(
            notion_client_id=require_env("NOTION_CLIENT_ID"),
            notion_client_secret=require_env("NOTION_CLIENT_SECRET"),
            notion_redirect_uri=require_env("NOTION_REDIRECT_URI"),
            frontend_url=require_env("FRONTEND_URL"),
            openai_api_key=require_env("OPENAI_API_KEY"),
            openai_model=os.environ.get("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL,
            environment=os.environ.get("ORACLE_ENVIRONMENT", "development"),
            sessions_table_name=os.environ.get("SESSIONS_TABLE_NAME") or None,
            structures_table_name=os.environ.get("STRUCTURES_TABLE_NAME") or None,
        )
