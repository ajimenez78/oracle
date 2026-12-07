"""Notion OAuth 2.0 flow: send the user to Notion and receive them back."""

import secrets
from urllib.parse import urlencode

from flask import Blueprint, Response, current_app, redirect, request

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