def test_get_health_returns_ok(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_health_is_only_under_api_prefix(client):
    response = client.get("/health")

    assert response.status_code == 404
