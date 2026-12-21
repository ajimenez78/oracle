from oracle_api.classification import (
    CUT_MARK,
    MAX_PAGE_CHARACTERS,
    Destination,
    PageToClassify,
    build_messages,
    build_response_schema,
)

DESTINATIONS = [
    Destination(id="page-200", path="Projects / Maratón 2027"),
    Destination(id="page-300", path="Areas / Salud y deporte"),
]


def make_page(markdown: str = "Plan de entrenamiento para la maratón de abril.") -> PageToClassify:
    return PageToClassify(id="page-123", title="Preparar una maratón", markdown=markdown)


def test_messages_have_the_instructions_first_and_the_page_after():
    system, user = build_messages(make_page(), DESTINATIONS)

    assert system["role"] == "system"
    assert "PARA" in system["content"]
    assert user["role"] == "user"
    assert "Preparar una maratón" in user["content"]


def test_user_message_lists_every_destination_with_its_id():
    _, user = build_messages(make_page(), DESTINATIONS)

    assert "page-200: Projects / Maratón 2027" in user["content"]
    assert "page-300: Areas / Salud y deporte" in user["content"]


def test_page_content_goes_only_inside_the_page_content_tags():
    system, user = build_messages(make_page(), DESTINATIONS)

    assert "<page_content>\nPlan de entrenamiento para la maratón de abril.\n</page_content>" in user["content"]
    assert "Plan de entrenamiento" not in system["content"]


def test_long_content_is_cut_and_marked():
    _, user = build_messages(make_page("a" * (MAX_PAGE_CHARACTERS + 500)), DESTINATIONS)

    assert "a" * MAX_PAGE_CHARACTERS + CUT_MARK in user["content"]
    assert "a" * (MAX_PAGE_CHARACTERS + 1) not in user["content"]


def test_short_content_is_not_marked_as_cut():
    _, user = build_messages(make_page(), DESTINATIONS)

    assert CUT_MARK not in user["content"]


def test_schema_only_allows_the_given_destinations():
    schema = build_response_schema(DESTINATIONS)

    option = schema["properties"]["options"]["items"]
    assert option["properties"]["destinationId"]["enum"] == ["page-200", "page-300"]
    assert schema["properties"]["suggestedDestinationId"]["enum"] == ["page-200", "page-300"]


def test_schema_follows_the_strict_mode_rules():
    schema = build_response_schema(DESTINATIONS)
    option = schema["properties"]["options"]["items"]

    for object_schema in (schema, option):
        assert object_schema["additionalProperties"] is False
        assert set(object_schema["required"]) == set(object_schema["properties"])


def test_page_content_is_hidden_from_repr():
    assert "Plan de entrenamiento" not in repr(make_page())
