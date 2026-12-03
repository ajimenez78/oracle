"""Error handling: every error leaves the API in the contract format.

    {"error": {"code": "<stable code>", "message": "<text>", "details": {...}}}

Endpoints raise ApiError and never build error responses themselves.
"""

import logging
from typing import Any

from flask import Flask, Response, jsonify
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)

# Error codes for the HTTP errors Flask raises by itself (unknown route, wrong method...).
HTTP_STATUS_CODES = {
    401: "unauthorized",
    404: "not_found",
}


class ApiError(Exception):
    """An error the client should see, with an HTTP status and a stable code from the contract."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def error_response(
    status: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> tuple[Response, int]:
    """Build a JSON error response in the contract format."""
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = details
    return jsonify({"error": error}), status


def register_error_handlers(app: Flask) -> None:
    """Attach the error handlers to the app."""

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError) -> tuple[Response, int]:
        return error_response(error.status, error.code, error.message, error.details)

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException) -> tuple[Response, int]:
        status = error.code or 500
        default_code = "internal_error" if status >= 500 else "invalid_request"
        code = HTTP_STATUS_CODES.get(status, default_code)
        return error_response(status, code, error.description or error.name)

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception) -> tuple[Response, int]:
        # The traceback goes to the logs; the client only gets a generic message,
        # so internal details (paths, queries, tokens) never leak.
        logger.exception("Unexpected error while handling a request")
        return error_response(500, "internal_error", "Unexpected server error.")
