"""/api/structure: which Notion pages are the PARA structure of the user."""

import logging
import uuid

from flask import Blueprint, current_app, request

from oracle_api.routes.pages import page_to_json

from ..authentication import require_session
from ..errors import ApiError
from ..llm import AnalysisError
from ..notion import NotionError, NotionPage
from ..structure import PARA_CATEGORIES, collect_pages, get_structure_pages, suggest_structure

logger = logging.getLogger(__name__)

structure_blueprint = Blueprint("structure", __name__, url_prefix="/structure")


@structure_blueprint.get("")
def get_structure() -> dict:
    """operationId: getStructure."""
    session = require_session()
    store = current_app.config["STRUCTURE_STORE"]
    page_ids = store.get(session.workspace_id, session.notion_user_id)
    return structure_to_json(load_pages(session.notion_access_token, page_ids))


@structure_blueprint.patch("")
def confirm_structure() -> dict:
    """operationId: confirmStructure. Saves everything or nothing, and never writes to Notion."""
    session = require_session()
    confirmed = read_confirmed_ids(request.get_json(silent=True))
    store = current_app.config["STRUCTURE_STORE"]
    page_ids = {**store.get(session.workspace_id, session.notion_user_id), **confirmed}
    if len(set(page_ids.values())) < len(page_ids):
        raise ApiError(400, "invalid_structure", "A page cannot be in two categories.")

    pages = load_pages(session.notion_access_token, page_ids)
    not_accessible = [category for category in confirmed if pages[category] is None]
    if not_accessible:
        raise ApiError(
            400,
            "invalid_structure",
            "Oracle cannot access some of the pages.",
            {"categories": not_accessible},
        )
    store.save(session.workspace_id, session.notion_user_id, page_ids)
    return structure_to_json(pages)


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
        "page": page_to_json(page),
    }


def read_confirmed_ids(body: object) -> dict[str, str]:
    """The page id of each category in a ConfirmStructureRequest, or a 400 when it is not valid."""
    error = ApiError(400, "invalid_request", "The body must list one or more categories with their pageId.")
    if not isinstance(body, dict) or set(body) != {"categories"}:
        raise error
    items = body["categories"]
    if not isinstance(items, list) or not items:
        raise error

    page_ids = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {"category", "pageId"}:
            raise error
        category = item["category"]
        if category not in PARA_CATEGORIES or category in page_ids:
            raise error
        try:
            page_ids[category] = str(uuid.UUID(item["pageId"]))
        except (ValueError, AttributeError) as not_a_uuid:
            raise error from not_a_uuid
    return page_ids


def load_pages(access_token: str, page_ids: dict[str, str]) -> dict[str, NotionPage | None]:
    """The pages of the saved categories, or a 502 when Notion fails."""
    try:
        return get_structure_pages(access_token, page_ids)
    except NotionError as error:
        logger.warning("Notion could not get the structure pages: %s", error)
        raise ApiError(502, "notion_error", "Notion could not get the pages. Try again later.") from error


def structure_to_json(pages: dict[str, NotionPage | None]) -> dict:
    """A Structure of the contract."""
    categories = []
    for category in PARA_CATEGORIES:
        if category not in pages:
            categories.append({"category": category, "status": "missing"})
        elif pages[category] is None:
            categories.append({"category": category, "status": "unavailable"})
        else:
            page = page_to_json(pages[category])
            categories.append({"category": category, "status": "confirmed", "page": page})
    complete = all(item["status"] == "confirmed" for item in categories)
    return {"complete": complete, "categories": categories}


def page_to_json(page: NotionPage) -> dict:
    """A StructurePage of the contract."""
    return {"id": page.id, "title": page.title, "url": page.url}