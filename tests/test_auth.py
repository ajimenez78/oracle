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


CALLBACK_URL = "/api/auth/notion/callback"


def test_callback_with_valid_state_redirects_to_frontend(client):
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?code=some-code&state=expected-state")

    assert response.status_code == 302
    assert response.headers["Location"] == "http://localhost:3000"


def test_callback_with_wrong_state_redirects_with_invalid_state(client):
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?code=some-code&state=forged-state")

    assert response.headers["Location"] == "http://localhost:3000?error=invalid_state"


def test_callback_without_state_cookie_redirects_with_invalid_state(client):
    response = client.get(f"{CALLBACK_URL}?code=some-code&state=any-state")

    assert response.headers["Location"] == "http://localhost:3000?error=invalid_state"


def test_callback_when_user_denies_access_redirects_with_access_denied(client):
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?error=access_denied&state=expected-state")

    assert response.headers["Location"] == "http://localhost:3000?error=access_denied"


def test_callback_without_code_redirects_with_invalid_request(client):
    client.set_cookie("oracle_oauth_state", "expected-state")

    response = client.get(f"{CALLBACK_URL}?state=expected-state")

    assert response.headers["Location"] == "http://localhost:3000?error=invalid_request"


def test_callback_deletes_the_state_cookie(client):
    client.set_cookie("oracle_oauth_state", "expected-state")

    client.get(f"{CALLBACK_URL}?code=some-code&state=expected-state")

    assert client.get_cookie("oracle_oauth_state") is None