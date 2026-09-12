from typing import Any

import pytest

from scripts.response_shapes import BareArray, UnnamedBody, shape_problems

ITEM = {"$ref": "#/components/schemas/ItemPublic"}
ARRAY = {"type": "array", "items": ITEM}
OBJECT = {"$ref": "#/components/schemas/ItemsPublic"}
NAMED_ARRAY = {"$ref": "#/components/schemas/ItemListPublic"}
SCHEMAS = {
    "ItemPublic": {"type": "object"},
    "ItemsPublic": {"type": "object", "properties": {"data": ARRAY}},
    "ItemListPublic": ARRAY,
}


@pytest.mark.parametrize(
    ("method", "status"), [("get", "200"), ("post", "201")]
)
def test_a_bare_array_success_response_is_refused(
    method: str, status: str
) -> None:
    document = answering(method, status, ARRAY)

    assert shape_problems(document) == [
        BareArray(method.upper(), "/things", status)
    ]


def test_a_named_array_is_refused() -> None:
    document = answering("get", "200", NAMED_ARRAY)

    assert shape_problems(document) == [BareArray("GET", "/things", "200")]


def test_a_list_inside_a_named_object_is_allowed() -> None:
    assert shape_problems(answering("get", "200", OBJECT)) == []


@pytest.mark.parametrize(
    "body",
    [
        {"type": "object", "additionalProperties": {"type": "string"}},
        {"type": "string"},
        {"oneOf": [ITEM, OBJECT]},
        {"anyOf": [ITEM, {"type": "null"}]},
        {},
    ],
    ids=["dict", "string", "one-of", "any-of", "empty"],
)
def test_an_unnamed_json_body_is_refused(body: dict[str, Any]) -> None:
    document = answering("get", "200", body)

    assert shape_problems(document) == [UnnamedBody("GET", "/things", "200")]


def test_a_json_media_type_with_a_suffix_is_checked() -> None:
    document = answering(
        "get", "200", {"type": "string"}, "application/problem+json"
    )

    assert shape_problems(document) == [UnnamedBody("GET", "/things", "200")]


def test_a_body_that_is_not_json_is_not_checked() -> None:
    document = answering("get", "200", {"type": "string"}, "text/calendar")

    assert shape_problems(document) == []


def test_a_response_with_no_body_is_allowed() -> None:
    document: dict[str, Any] = {
        "paths": {"/things": {"get": {"responses": {"303": {}}}}}
    }

    assert shape_problems(document) == []


@pytest.mark.parametrize("status", ["422", "default"])
def test_an_error_response_is_not_checked(status: str) -> None:
    assert shape_problems(answering("get", status, ARRAY)) == []
    assert shape_problems(answering("get", status, {})) == []


def test_a_bare_array_message_names_the_route_and_the_fix() -> None:
    message = str(BareArray("GET", "/things", "200"))

    assert "GET /things" in message
    assert "data" in message


def test_an_unnamed_body_message_names_the_route_and_the_fix() -> None:
    message = str(UnnamedBody("GET", "/things", "200"))

    assert "GET /things" in message
    assert "Public" in message


def answering(
    method: str,
    status: str,
    schema: dict[str, Any],
    media_type: str = "application/json",
) -> dict[str, Any]:
    """A document with one route that answers with one schema."""
    response = {"content": {media_type: {"schema": schema}}}
    return {
        "paths": {"/things": {method: {"responses": {status: response}}}},
        "components": {"schemas": SCHEMAS},
    }
