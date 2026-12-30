"""All API routes, grouped under the /api prefix of the contract.

Each resource (health, auth, pages, proposals, changes) has its own module and
blueprint, registered here inside the parent `api` blueprint.
"""

from flask import Blueprint

from .auth import auth_blueprint
from .health import health_blueprint
from .pages import pages_blueprint
from .structure import structure_blueprint

api_blueprint = Blueprint("api", __name__, url_prefix="/api")
api_blueprint.register_blueprint(auth_blueprint)
api_blueprint.register_blueprint(health_blueprint)
api_blueprint.register_blueprint(pages_blueprint)
api_blueprint.register_blueprint(structure_blueprint)
