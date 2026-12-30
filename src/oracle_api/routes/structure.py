"""/api/structure: which Notion pages are the PARA structure of the user."""

import logging

from flask import Blueprint, current_app

from ..authentication import require_session
from ..errors import ApiError
from ..llm import AnalysisError
from ..notion import NotionError, NotionPage
from ..structure import collect_pages, suggest_structure

logger = logging.getLogger(__name__)

structure_blueprint = Blueprint("structure", __name__, url_prefix="/structure")


@structure_blueprint.post("/detect")
def detect_structure() -> dict:
    """operationId: detectStructure. Only a suggestion: it saves nothing and never writes to Notion."""
    session = require_session()
    try:
        pages, truncated = collect_pages(session.notion_access_token)
        suggested = suggest_structure(pages, current_app.config["SETTINGS"])
    except NotionError as error:
        logger.warning("Notion page search failed: %s", error)
        raise ApiError(502, "notion_error", "Notion could not list the pages. Try again later.") from error
    except AnalysisError as error:
        logger.warning("Structure detection failed: %s", error)
        raise ApiError(
            502, "analysis_failed", "The structure could not be detected. Try again later."
        ) from error
    return {
        "truncated": truncated,
        "categories": [category_to_json(category, page) for category, page in suggested.items()],
    }


def category_to_json(category: str, page: NotionPage | None) -> dict:
    """A SuggestedCategory of the contract."""
    if page is None:
        return {"category": category, "status": "not_found"}
    return {
        "category": category,
        "status": "suggested",
        "page": {"id": page.id, "title": page.title, "url": page.url},
    }
