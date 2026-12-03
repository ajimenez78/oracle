"""Every error must leave the API in the contract format: {"error": {"code", "message"}}."""

from oracle_api.errors import ApiError


def test_unknown_route_returns_not_found(client):
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "not_found"


def test_wrong_method_returns_invalid_request(client):
    response = client.post("/api/health")

    assert response.status_code == 405
    assert response.get_json()["error"]["code"] == "invalid_request"


def test_api_error_uses_its_status_code_and_details(app):
    def raise_conflict():
        raise ApiError(409, "undo_conflict", "Pages were moved.", {"pageIds": ["page-123"]})

    app.add_url_rule("/api/test-conflict", view_func=raise_conflict)

    response = app.test_client().get("/api/test-conflict")

    assert response.status_code == 409
    assert response.get_json() == {
        "error": {
            "code": "undo_conflict",
            "message": "Pages were moved.",
            "details": {"pageIds": ["page-123"]},
        }
    }


def test_unexpected_error_returns_internal_error_without_details(app):
    def crash():
        raise RuntimeError("secret internal detail")

    app.add_url_rule("/api/test-crash", view_func=crash)

    response = app.test_client().get("/api/test-crash")

    assert response.status_code == 500
    body = response.get_json()
    assert body["error"]["code"] == "internal_error"
    assert "secret internal detail" not in response.get_data(as_text=True)
