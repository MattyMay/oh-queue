"""Check that each JSON success body is a named schema, and not an array.

The frontend client checks a body only against a named schema, so a body
with no name goes unchecked. A list goes inside an object, such as
`CoursesWithRolePublic`, with the items in `data`. The object can take more
fields later, such as a count, without breaking callers. A union goes
inside a `RootModel`, such as `QueueForRolePublic`.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

METHODS = frozenset(
    {"get", "head", "options", "trace", "post", "put", "patch", "delete"}
)
REF_PREFIX = "#/components/schemas/"


@dataclass(frozen=True)
class BareArray:
    """A success response whose body is a JSON array, named or not.

    Attributes:
        method: The route's HTTP method.
        path: The route's path.
        status: The response status.
    """

    method: str
    path: str
    status: str

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        return (
            f"{self.method} {self.path}: the {self.status} response is a "
            f"bare array. Put the list in the `data` field of a Public "
            f"schema."
        )


@dataclass(frozen=True)
class UnnamedBody:
    """A success response whose JSON body has no schema name.

    Attributes:
        method: The route's HTTP method.
        path: The route's path.
        status: The response status.
    """

    method: str
    path: str
    status: str

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        return (
            f"{self.method} {self.path}: the {self.status} response has no "
            f"schema name. Return a Public schema, or a RootModel Public "
            f"schema for a union."
        )


type ShapeProblem = BareArray | UnnamedBody
"""A success response with a shape the API does not allow."""


def shape_problems(document: dict[str, Any]) -> list[ShapeProblem]:
    """Find each success response with a JSON body the API does not allow.

    A body must be a named schema, and must not be an array. A body that is
    an array is a `BareArray` even when it has a name. A body that is not
    JSON is not checked.

    Args:
        document: An OpenAPI document, as `FastAPI.openapi()` returns it.

    Returns:
        One entry per response, sorted by its message.
    """
    return sorted(_problems(document), key=str)


def _problems(document: dict[str, Any]) -> Iterator[ShapeProblem]:
    """Yield the problem with each 2xx JSON body, if it has one."""
    components: dict[str, Any] = document.get("components", {})
    schemas: dict[str, Any] = components.get("schemas", {})
    paths: dict[str, dict[str, Any]] = document.get("paths", {})
    for path, item in paths.items():
        for method, operation in item.items():
            if method not in METHODS:
                continue
            responses: dict[str, Any] = operation.get("responses", {})
            for status, response in responses.items():
                if not status.startswith("2"):
                    continue
                content: dict[str, Any] = response.get("content", {})
                for media_type, media in content.items():
                    if not _is_json(media_type):
                        continue
                    body: dict[str, Any] = media.get("schema", {})
                    if _resolved(body, schemas).get("type") == "array":
                        yield BareArray(method.upper(), path, status)
                    elif "$ref" not in body:
                        yield UnnamedBody(method.upper(), path, status)


def _is_json(media_type: str) -> bool:
    """Tell if a media type is JSON, such as `application/problem+json`."""
    return media_type == "application/json" or media_type.endswith("+json")


def _resolved(
    schema: dict[str, Any], schemas: dict[str, Any]
) -> dict[str, Any]:
    """Follow `$ref` links from a schema to the schema they name."""
    while (ref := schema.get("$ref")) is not None:
        schema = schemas[ref.removeprefix(REF_PREFIX)]
    return schema
