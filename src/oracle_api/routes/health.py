"""GET /api/health: check that the API is running."""

from flask import Blueprint

health_blueprint = Blueprint("health", __name__)


@health_blueprint.get("/health")
def get_health() -> dict[str, str]:
    """operationId: getHealth. Does not call any external service."""
    return {"status": "ok"}
