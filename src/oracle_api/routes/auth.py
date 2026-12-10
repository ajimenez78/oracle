"""Notion OAuth 2.0 flow: send the user to Notion and receive them back."""

import logging
import secrets
from urllib.parse import urlencode

from flask import Blueprint, Response, current_app, redirect, request

from ..notion import NotionError, exchange_code_for_token

logger = logging.getLogger(__name__)

NOTION_AUTHORIZE_URL = "https://api.notion.com/v1/oauth/authorize"
OAUTH_STATE_COOKIE = "oracle_oauth_state"
OAUTH_STATE_MAX_AGE_SECONDS = 600 # the user has 10 minutes to accept in Notion


auth_blueprint = Blueprint("auth", __name__, url_prefix="/auth")


@auth_blueprint.get("/notion")
def start_notion_auth() -> Response:
    settings = current_app.config["SETTINGS"]
    state = secrets.token_urlsafe(32)  # generate a secure random state
    query = urlencode(
        {
            "client_id": settings.notion_client_id,
            "redirect_uri": settings.notion_redirect_uri,
            "response_type": "code",
            "owner": "user",
            "state": state,
        }
    )
    response = redirect(f"{NOTION_AUTHORIZE_URL}?{query}")
    response.set_cookie(
        OAUTH_STATE_COOKIE,
        state,
        max_age=OAUTH_STATE_MAX_AGE_SECONDS,
        httponly=True, # The javascript of the page cannot create the cookie, only the server can
        secure=request.is_secure, # Only send the cookie over HTTPS if the request is secure
        samesite="Lax" # Why lax and not strict? Lax allows the cookie to be sent on top-level navigations, which is suitable for OAuth redirects.
    )
    return response

@auth_blueprint.get("/notion/callback")
def complete_notion_auth() -> Response:
    settings = current_app.config["SETTINGS"]

    expected_state = request.cookies.get(OAUTH_STATE_COOKIE, "")
    received_state = request.args.get("state", "")

    if not expected_state or not secrets.compare_digest(expected_state.encode(), received_state.encode()):
        response = redirect_to_frontend(settings.frontend_url, error="invalid_state")
    elif request.args.get("error"):
        response = redirect_to_frontend(settings.frontend_url, error="access_denied")
    elif not request.args.get("code"):
        response = redirect_to_frontend(settings.frontend_url, error="invalid_request")
    else:
        try:
            exchange_code_for_token(request.args["code"], settings)
        except NotionError as error: # Not send apiError, because the web doesnt arrive from the frontend directly, it follows redirects.
            logger.warning("Notion OAuth code exchange failed: %s", error)
            response = redirect_to_frontend(settings.frontend_url, error="notion_error")
        else:
            # TODO 4c.3: store the token and create the session.
            response = redirect_to_frontend(settings.frontend_url)

    response.delete_cookie(OAUTH_STATE_COOKIE)
    return response


def redirect_to_frontend(frontend_url: str, error: str | None = None) -> Response:
    """Send the browser back to the frontend, with an error code when the flow failed."""
    if error is None:
        return redirect(frontend_url)
    return redirect(f"{frontend_url}?{urlencode({'error': error})}")