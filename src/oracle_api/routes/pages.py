"""GET /api/pages: the Notion pages the user shared with Oracle."""

import logging

from flask import Blueprint, request

from ..authentication import require_session
from ..errors import ApiError
from ..notion import NotionError, NotionPage, list_pages

logger = logging.getLogger(__name__)

pages_blueprint = Blueprint("pages", __name__)


@pages_blueprint.get("/pages")
def get_pages() -> dict:
    """operationId: listPages. One batch of pages; `cursor` asks for the next one."""
    session = require_session()
    try:
        page_list = list_pages(session.notion_access_token, request.args.get("cursor"))
    except NotionError as error:
        logger.warning("Notion page search failed: %s", error)
        raise ApiError(502, "notion_error", "Notion could not list the pages. Try again later.") from error
    return {
        "pages": [page_to_json(page) for page in page_list.pages],
        "nextCursor": page_list.next_cursor,
    }


def page_to_json(page: NotionPage) -> dict:
    """A NotionPage in the contract format (camelCase keys)."""
    return {
        "id": page.id,
        "title": page.title,
        "url": page.url,
        "parentType": page.parent_type,
        "parentId": page.parent_id,
        "lastEditedTime": page.last_edited_time,
    }
