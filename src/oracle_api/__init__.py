"""Oracle backend API (Flask)."""

from flask import Flask

from .config import Settings
from .errors import register_error_handlers
from .routes import api_blueprint
from .sessions import DynamoDbSessionStore, InMemorySessionStore, SessionStore
from .structure_store import DynamoDbStructureStore, InMemoryStructureStore, StructureStore


def create_app(
    settings: Settings | None = None,
    session_store: SessionStore | None = None,
    structure_store: StructureStore | None = None,
) -> Flask:
    """Build and configure the Flask app (app factory pattern).

    Tests pass their own Settings; Lambda and local runs read them from the
    environment.
    """
    # static_folder=None: this is a JSON API and serves no static files.
    app = Flask(__name__, static_folder=None)
    settings = settings or Settings.from_env()
    app.config["SETTINGS"] = settings
    app.config["SESSION_STORE"] = session_store or build_session_store(settings)
    app.config["STRUCTURE_STORE"] = structure_store or build_structure_store(settings)

    # Keep JSON keys in the order we write them (as in the contract) and
    # send non-ASCII text, such as "Maratón", as is instead of \u escapes.
    app.json.sort_keys = False
    app.json.ensure_ascii = False

    register_error_handlers(app)
    app.register_blueprint(api_blueprint)
    return app


def build_session_store(settings: Settings) -> SessionStore:
    """Use DynamoDB when there is a table, as in Lambda, and memory otherwise."""
    if settings.sessions_table_name:
        return DynamoDbSessionStore(settings.sessions_table_name)
    return InMemorySessionStore()


def build_structure_store(settings: Settings) -> StructureStore:
    """Use DynamoDB when there is a table, as in Lambda, and memory otherwise."""
    if settings.structures_table_name:
        return DynamoDbStructureStore(settings.structures_table_name)
    return InMemoryStructureStore()
