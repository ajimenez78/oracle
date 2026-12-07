from urllib.parse import parse_qs, urlparse


def test_start_notion_auth_redirects_to_notion(client):
    response = client.get("/api/auth/notion")

    assert response.status_code == 302

    location = urlparse(response.headers["Location"])
    assert location.scheme == "https"
    assert location.netloc == "api.notion.com"
    assert location.path == "/v1/oauth/authorize"

    query = parse_qs(location.query)
    assert query["client_id"] == ["test_client_id"]
    assert query["redirect_uri"] == ["http://localhost:5000/api/auth/notion/callback"]
    assert query["response_type"] == ["code"]
    assert query["owner"] == ["user"]

def test_start_notion_auth_stores_the_state_in_a_cookie(client):
    response = client.get("/api/auth/notion")

    query = parse_qs(urlparse(response.headers["Location"]).query)
    cookie = client.get_cookie("oracle_oauth_state")

    assert cookie is not None
    assert cookie.value == query["state"][0]
    assert cookie.http_only
    assert cookie.same_site == "Lax"


def test_start_notion_auth_creates_a_new_state_each_time(client):
    first = client.get("/api/auth/notion")
    second = client.get("/api/auth/notion")

    first_state = parse_qs(urlparse(first.headers["Location"]).query)["state"][0]
    second_state = parse_qs(urlparse(second.headers["Location"]).query)["state"][0]

    assert first_state != second_state