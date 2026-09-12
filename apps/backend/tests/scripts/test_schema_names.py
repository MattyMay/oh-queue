from typing import Any

import pytest

from scripts.schema_names import (
    SUFFIXES,
    MissingSuffix,
    MisusedSuffix,
    Use,
    naming_problems,
)


@pytest.mark.parametrize(
    "name",
    [
        "UserBase",
        "UserCreate",
        "UserUpdate",
        "UserPublic",
        "UsersPublic",
        "QueueStatsPublic",
        "HTTPError",
        "HTTPValidationError",
        "ValidationError",
    ],
)
def test_names_with_a_listed_suffix(name: str) -> None:
    assert naming_problems(schemas_only(name)) == []


@pytest.mark.parametrize(
    "name",
    [
        "User",
        "UserRead",
        "QueueStats",
        "Public",
        "Body_login_post",
        "UserPublic-Output",
    ],
)
def test_names_without_a_listed_suffix(name: str) -> None:
    assert naming_problems(schemas_only(name)) == [MissingSuffix(name)]


@pytest.mark.parametrize(
    ("name", "generated"),
    [
        ("UserRead", False),
        ("Body_login_post", True),
        ("UserPublic-Output", True),
    ],
)
def test_a_missing_suffix_message_names_the_schema_and_the_suffixes(
    name: str, generated: bool
) -> None:
    problem = MissingSuffix(name)
    message = str(problem)

    assert problem.generated == generated
    assert name in message
    assert all(suffix in message for suffix in SUFFIXES)


@pytest.mark.parametrize(
    ("name", "method", "place"),
    [
        ("UserCreate", "POST", "body"),
        ("UserUpdate", "PATCH", "body"),
        ("UserUpdate", "PUT", "body"),
        ("UserPublic", "GET", "200"),
        ("UserPublic", "POST", "201"),
        ("UserPublic", "PATCH", "200"),
        ("HTTPError", "GET", "401"),
        ("HTTPError", "DELETE", "default"),
    ],
)
def test_uses_the_suffix_allows(name: str, method: str, place: str) -> None:
    assert naming_problems(used_by(name, method, place)) == []


@pytest.mark.parametrize(
    ("name", "method", "place"),
    [
        ("UserUpdate", "GET", "200"),
        ("UserCreate", "PATCH", "body"),
        ("UserCreate", "PUT", "body"),
        ("UserUpdate", "POST", "body"),
        ("UserPublic", "POST", "body"),
        ("UserPublic", "GET", "404"),
        ("HTTPError", "GET", "200"),
        ("UserBase", "GET", "200"),
        ("UserBase", "POST", "body"),
    ],
)
def test_uses_the_suffix_refuses(name: str, method: str, place: str) -> None:
    problems = naming_problems(used_by(name, method, place))

    assert len(problems) == 1
    assert isinstance(problems[0], MisusedSuffix)
    assert problems[0].name == name
    assert problems[0].use.method == method


def test_a_list_response_counts_as_a_use() -> None:
    document = used_by("UserUpdate", "GET", "200")
    response = document["paths"]["/things"]["get"]["responses"]["200"]
    schema = response["content"]["application/json"]["schema"]
    response["content"]["application/json"]["schema"] = {
        "type": "array",
        "items": schema,
    }

    assert len(naming_problems(document)) == 1


def test_a_nested_schema_shares_the_use_of_its_holder() -> None:
    document = used_by(
        "UserCreate", "POST", "body", holds={"UserCreate": ["AddressCreate"]}
    )

    assert naming_problems(document) == []


def test_a_nested_schema_is_refused_where_its_holder_is_used() -> None:
    document = used_by(
        "UserPublic", "GET", "200", holds={"UserPublic": ["AddressCreate"]}
    )

    assert naming_problems(document) == [
        MisusedSuffix(
            "AddressCreate",
            "Create",
            Use("GET", "/things", "success response", via=("UserPublic",)),
        )
    ]


@pytest.mark.parametrize("method", ["PUT", "PATCH"])
def test_a_new_resource_may_sit_inside_a_put_or_patch_body(method: str) -> None:
    document = used_by(
        "QueueUpdate", method, "body", holds={"QueueUpdate": ["TicketCreate"]}
    )

    assert naming_problems(document) == []


@pytest.mark.parametrize("method", ["GET", "DELETE"])
def test_a_new_resource_may_not_sit_inside_other_bodies(method: str) -> None:
    document = used_by(
        "QueueUpdate", method, "body", holds={"QueueUpdate": ["TicketCreate"]}
    )

    problems = naming_problems(document)

    assert (
        MisusedSuffix(
            "TicketCreate",
            "Create",
            Use(method, "/things", "request body", via=("QueueUpdate",)),
        )
        in problems
    )


def test_a_schema_nested_deeper_is_checked() -> None:
    holds = {"UsersPublic": ["UserPublic"], "UserPublic": ["AddressUpdate"]}
    document = used_by("UsersPublic", "GET", "200", holds=holds)

    assert naming_problems(document) == [
        MisusedSuffix(
            "AddressUpdate",
            "Update",
            Use(
                "GET",
                "/things",
                "success response",
                via=("UsersPublic", "UserPublic"),
            ),
        )
    ]


def test_a_misused_suffix_message_names_the_schema_route_and_holders() -> None:
    use = Use(
        "GET", "/things", "success response", via=("UsersPublic", "UserPublic")
    )

    message = str(MisusedSuffix("AddressCreate", "Create", use))

    assert "AddressCreate" in message
    assert "GET /things" in message
    assert "UsersPublic" in message
    assert "UserPublic" in message
    assert SUFFIXES["Create"].meaning in message


def test_a_schema_that_holds_itself_is_checked_once() -> None:
    holds = {
        "NodePublic": ["NodePublic", "EdgePublic"],
        "EdgePublic": ["NodePublic"],
    }
    document = used_by("NodePublic", "GET", "200", holds=holds)

    assert naming_problems(document) == []


def test_an_enum_needs_no_suffix() -> None:
    document = used_by(
        "UserPublic", "GET", "200", holds={"UserPublic": ["Role"]}
    )
    document["components"]["schemas"]["Role"] = {
        "type": "string",
        "enum": ["Admin", "Staff", "Student"],
    }

    assert naming_problems(document) == []


def schemas_only(name: str) -> dict[str, Any]:
    """A document that defines one schema and has no routes."""
    return {"paths": {}, "components": {"schemas": {name: {}}}}


def used_by(
    name: str,
    method: str,
    place: str,
    holds: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """A document with one route that uses one schema.

    Args:
        name: The schema the route uses.
        method: The route's HTTP method.
        place: `body` for the request body, or the response status that uses it.
        holds: For each schema, the schemas its properties point at.
    """
    content = {
        "application/json": {"schema": {"$ref": f"#/components/schemas/{name}"}}
    }
    operation: dict[str, Any] = {"responses": {}}
    if place == "body":
        operation["requestBody"] = {"content": content}
    else:
        operation["responses"][place] = {"content": content}
    return {
        "paths": {"/things": {method.lower(): operation}},
        "components": {"schemas": schemas(name, holds or {})},
    }


def schemas(name: str, holds: dict[str, list[str]]) -> dict[str, Any]:
    """The `components.schemas` for a route's schema and those it holds."""
    names = {
        name,
        *holds,
        *(child for children in holds.values() for child in children),
    }
    return {
        each: {
            "properties": {
                child: {"$ref": f"#/components/schemas/{child}"}
                for child in holds.get(each, [])
            }
        }
        for each in names
    }
