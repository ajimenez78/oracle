import pytest

from oracle_api.notion import NotionError
from test_structure import make_page

STRUCTURE_URL = "/api/structure"
OWNER = ("test-workspace", "test-user-id")  # The user of logged_in_client.

PROJECTS_ID = "11111111-1111-1111-1111-111111111111"
AREAS_ID = "22222222-2222-2222-2222-222222222222"
RESOURCES_ID = "33333333-3333-3333-3333-333333333333"
ARCHIVES_ID = "44444444-4444-4444-4444-444444444444"
ALL_IDS = {
    "projects": PROJECTS_ID,
    "areas": AREAS_ID,
    "resources": RESOURCES_ID,
    "archives": ARCHIVES_ID,
}


@pytest.fixture
def notion_pages(monkeypatch):
    """The pages Oracle can access, by id. Tests change it to delete or rename pages."""
    pages = {
        page_id: make_page(page_id, f"Title of {category}", "workspace", None)
        for category, page_id in ALL_IDS.items()
    }
    monkeypatch.setattr("oracle_api.structure.get_page", lambda token, page_id: pages.get(page_id))
    return pages


@pytest.fixture
def failing_notion(monkeypatch):
    def fail(access_token, page_id):
        raise NotionError("Notion is down")

    monkeypatch.setattr("oracle_api.structure.get_page", fail)


def make_body(**page_ids: str) -> dict:
    items = [{"category": category, "pageId": page_id} for category, page_id in page_ids.items()]
    return {"categories": items}


def read_statuses(response) -> dict[str, str]:
    return {item["category"]: item["status"] for item in response.get_json()["categories"]}


# --- GET /api/structure ---


def test_structure_is_missing_before_anything_is_confirmed(logged_in_client, notion_pages):
    response = logged_in_client.get(STRUCTURE_URL)

    assert response.status_code == 200
    assert response.get_json() == {
        "complete": False,
        "categories": [
            {"category": "projects", "status": "missing"},
            {"category": "areas", "status": "missing"},
            {"category": "resources", "status": "missing"},
            {"category": "archives", "status": "missing"},
        ],
    }


def test_structure_with_the_four_pages_is_complete(logged_in_client, structure_store, notion_pages):
    structure_store.save(*OWNER, ALL_IDS)

    body = logged_in_client.get(STRUCTURE_URL).get_json()

    assert body["complete"] is True
    assert body["categories"][0] == {
        "category": "projects",
        "status": "confirmed",
        "page": {
            "id": PROJECTS_ID,
            "title": "Title of projects",
            "url": f"https://www.notion.so/{PROJECTS_ID}",
        },
    }


def test_renamed_page_is_still_confirmed(logged_in_client, structure_store, notion_pages):
    structure_store.save(*OWNER, ALL_IDS)
    notion_pages[PROJECTS_ID] = make_page(PROJECTS_ID, "New name", "workspace", None)

    category = logged_in_client.get(STRUCTURE_URL).get_json()["categories"][0]

    assert category["status"] == "confirmed"
    assert category["page"]["title"] == "New name"


def test_deleted_page_is_unavailable_and_the_rest_stay_confirmed(
    logged_in_client, structure_store, notion_pages
):
    structure_store.save(*OWNER, ALL_IDS)
    del notion_pages[AREAS_ID]

    response = logged_in_client.get(STRUCTURE_URL)

    assert response.get_json()["complete"] is False
    assert response.get_json()["categories"][1] == {"category": "areas", "status": "unavailable"}
    assert list(read_statuses(response).values()).count("confirmed") == 3


def test_structure_of_another_user_is_not_visible(logged_in_client, structure_store, notion_pages):
    structure_store.save("test-workspace", "another-user", ALL_IDS)

    assert set(read_statuses(logged_in_client.get(STRUCTURE_URL)).values()) == {"missing"}


def test_get_structure_when_notion_fails_returns_notion_error(
    logged_in_client, structure_store, failing_notion
):
    structure_store.save(*OWNER, ALL_IDS)

    response = logged_in_client.get(STRUCTURE_URL)

    assert response.status_code == 502
    assert response.get_json()["error"]["code"] == "notion_error"


@pytest.mark.parametrize("method", ["GET", "PATCH"])
def test_structure_without_session_returns_unauthorized(client, method):
    assert client.open(STRUCTURE_URL, method=method).status_code == 401


# --- PATCH /api/structure ---


def test_confirmed_pages_are_saved_and_returned(logged_in_client, structure_store, notion_pages):
    response = logged_in_client.patch(STRUCTURE_URL, json=make_body(**ALL_IDS))

    assert response.status_code == 200
    assert response.get_json()["complete"] is True
    assert structure_store.get(*OWNER) == ALL_IDS


def test_categories_not_listed_keep_their_page(logged_in_client, structure_store, notion_pages):
    structure_store.save(*OWNER, {"projects": PROJECTS_ID})

    response = logged_in_client.patch(STRUCTURE_URL, json=make_body(areas=AREAS_ID))

    assert read_statuses(response)["projects"] == "confirmed"
    assert structure_store.get(*OWNER) == {"projects": PROJECTS_ID, "areas": AREAS_ID}


def test_unavailable_page_does_not_block_other_categories(
    logged_in_client, structure_store, notion_pages
):
    structure_store.save(*OWNER, {"projects": PROJECTS_ID})
    del notion_pages[PROJECTS_ID]

    response = logged_in_client.patch(STRUCTURE_URL, json=make_body(areas=AREAS_ID))

    assert response.status_code == 200
    assert read_statuses(response)["projects"] == "unavailable"
    assert read_statuses(response)["areas"] == "confirmed"


@pytest.mark.parametrize("same_id", [PROJECTS_ID, PROJECTS_ID.replace("-", "")])
def test_same_page_in_two_categories_is_rejected(
    logged_in_client, structure_store, notion_pages, same_id
):
    """Notion ids are the same with and without hyphens."""
    structure_store.save(*OWNER, {"projects": PROJECTS_ID})

    response = logged_in_client.patch(STRUCTURE_URL, json=make_body(areas=same_id))

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_structure"
    assert structure_store.get(*OWNER) == {"projects": PROJECTS_ID}


def test_page_that_is_not_accessible_is_rejected_and_nothing_is_saved(
    logged_in_client, structure_store, notion_pages
):
    del notion_pages[AREAS_ID]

    response = logged_in_client.patch(
        STRUCTURE_URL, json=make_body(projects=PROJECTS_ID, areas=AREAS_ID)
    )

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_structure"
    assert response.get_json()["error"]["details"] == {"categories": ["areas"]}
    assert structure_store.get(*OWNER) == {}


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        {},
        {"categories": []},
        {"categories": "projects"},
        {"categories": ["projects"]},
        {"categories": [{"category": "projects"}]},
        {"categories": [{"category": "inbox", "pageId": PROJECTS_ID}]},
        {"categories": [{"category": ["projects"], "pageId": PROJECTS_ID}]},
        {"categories": [{"category": "projects", "pageId": "../users/me"}]},
        {"categories": [{"category": "projects", "pageId": 123}]},
        {"categories": [{"category": "projects", "pageId": PROJECTS_ID, "extra": 1}]},
        {"categories": [{"category": "projects", "pageId": PROJECTS_ID}] * 2},
        {**make_body(projects=PROJECTS_ID), "extra": 1},
    ],
)
def test_body_that_breaks_the_contract_is_rejected(
    logged_in_client, structure_store, notion_pages, body
):
    response = logged_in_client.patch(STRUCTURE_URL, json=body)

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"
    assert structure_store.get(*OWNER) == {}


def test_patch_structure_when_notion_fails_saves_nothing(
    logged_in_client, structure_store, failing_notion
):
    response = logged_in_client.patch(STRUCTURE_URL, json=make_body(projects=PROJECTS_ID))

    assert response.status_code == 502
    assert response.get_json()["error"]["code"] == "notion_error"
    assert structure_store.get(*OWNER) == {}
