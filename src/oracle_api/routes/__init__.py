"""All API routes, grouped under the /api prefix of the contract.

Each resource (health, auth, pages, proposals, changes) has its own module and
blueprint, registered here inside the parent `api` blueprint.
"""

from flask import Blueprint

from .health import health_blueprint

api_blueprint = Blueprint("api", __name__, url_prefix="/api")
api_blueprint.register_blueprint(health_blueprint)
