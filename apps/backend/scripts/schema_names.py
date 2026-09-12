"""Check schema names in an OpenAPI document against the naming convention.

`SUFFIXES` is the authoritative list. A schema name is a resource name and
then one of its suffixes. A schema that a route uses, as a request body or a
response, must use a suffix that allows that use. A schema inside another
schema shares the use of the one that holds it, at any depth.

An enum is a value, not a body, so its name needs no suffix.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from typing import Any, Literal

ANY_METHOD = frozenset(
    {"GET", "HEAD", "OPTIONS", "TRACE", "POST", "PUT", "PATCH", "DELETE"}
)
REF_PREFIX = "#/components/schemas/"

type JSON = dict[str, JSON] | list[JSON] | str | int | float | bool | None
type Role = Literal["request body", "success response", "error response"]


@dataclass(frozen=True)
class Suffix:
    """Where a schema whose name ends in this suffix may appear.

    Attributes:
        meaning: What a schema with this suffix is for, shown in messages.
        request_bodies: The methods whose request body may use it.
        nested_request_bodies: The methods whose request body may use it inside
            another schema, but not as the body itself.
        success_responses: The methods whose 2xx and 3xx responses may use it.
        error_responses: The methods whose 4xx, 5xx, and default responses
            may use it.
    """

    meaning: str
    request_bodies: frozenset[str] = field(default_factory=frozenset[str])
    nested_request_bodies: frozenset[str] = field(
        default_factory=frozenset[str]
    )
    success_responses: frozenset[str] = field(default_factory=frozenset[str])
    error_responses: frozenset[str] = field(default_factory=frozenset[str])

    def allows(self, use: "Use") -> bool:
        """Tell if a route may use a schema with this suffix in this way."""
        if use.role == "request body" and use.via:
            return (
                use.method in self.request_bodies | self.nested_request_bodies
            )
        methods = {
            "request body": self.request_bodies,
            "success response": self.success_responses,
            "error response": self.error_responses,
        }[use.role]
        return use.method in methods


SUFFIXES: dict[str, Suffix] = {
    "Base": Suffix("the fields other schemas share; no route uses it"),
    "Create": Suffix(
        "the body that creates one: a POST body, or inside a PUT or PATCH body",
        request_bodies=frozenset({"POST"}),
        nested_request_bodies=frozenset({"PUT", "PATCH"}),
    ),
    "Update": Suffix(
        "the body that changes one", request_bodies=frozenset({"PUT", "PATCH"})
    ),
    "Public": Suffix("what the API returns", success_responses=ANY_METHOD),
    "Error": Suffix("the body of an error", error_responses=ANY_METHOD),
}


@dataclass(frozen=True)
class Use:
    """One place where a route uses a schema.

    Attributes:
        method: The route's HTTP method.
        path: The route's path.
        role: What the schema is to the route.
        via: The schemas that hold this one, from the route's own schema inward.
            Empty when the route uses the schema directly.
    """

    method: str
    path: str
    role: Role
    via: tuple[str, ...] = ()


@dataclass(frozen=True)
class MissingSuffix:
    """A schema name that does not end in a listed suffix.

    Attributes:
        name: The schema name.
    """

    name: str

    @property
    def generated(self) -> bool:
        """Tell if FastAPI made the name up, rather than a Pydantic model."""
        return not self.name.isalnum()

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        listed = ", ".join(SUFFIXES)
        if self.generated:
            return (
                f"{self.name}: FastAPI made this name up. Give the body or "
                f"response its own Pydantic model, named with one of: "
                f"{listed}."
            )
        return (
            f"{self.name}: end the name in one of: {listed}, after a resource "
            f"name."
        )


@dataclass(frozen=True)
class MisusedSuffix:
    """A route that uses a schema in a way its suffix does not allow.

    Attributes:
        name: The schema name.
        suffix: The listed suffix the name ends in.
        use: How the route uses the schema.
    """

    name: str
    suffix: str
    use: Use

    def __str__(self) -> str:
        """Explain the problem and what the suffix is for."""
        use = self.use
        inside = "".join(f"inside {holder}, " for holder in reversed(use.via))
        return (
            f"{self.name}: used {inside}as the {use.role} of {use.method} "
            f"{use.path}, but {self.suffix} is for "
            f"{SUFFIXES[self.suffix].meaning}."
        )


type Problem = MissingSuffix | MisusedSuffix


def naming_problems(document: dict[str, Any]) -> list[Problem]:
    """Find each way the document's schema names break the convention.

    Args:
        document: An OpenAPI document, as `FastAPI.openapi()` returns it.

    Returns:
        One entry per problem, sorted by its message.
    """
    schemas: dict[str, Any] = document.get("components", {}).get("schemas", {})
    enums = {name for name, schema in schemas.items() if "enum" in schema}
    problems: list[Problem] = [
        MissingSuffix(name)
        for name in schemas
        if name not in enums and suffix_of(name) is None
    ]
    problems.extend(
        problem
        for name, use in _uses(document)
        if (problem := _use_problem(name, use)) is not None
    )
    return sorted(set(problems), key=str)


def suffix_of(name: str) -> str | None:
    """Return the listed suffix a schema name ends in, or `None`.

    The suffix must follow a resource name.
    """
    return next(
        (
            suffix
            for suffix in SUFFIXES
            if name.endswith(suffix) and len(name) > len(suffix)
        ),
        None,
    )


def _use_problem(name: str, use: Use) -> MisusedSuffix | None:
    """Find the problem when a route may not use this schema this way.

    Return `None` when it may, or when the name has no listed suffix.
    """
    suffix = suffix_of(name)
    if suffix is None or SUFFIXES[suffix].allows(use):
        return None
    return MisusedSuffix(name, suffix, use)


def _uses(document: dict[str, Any]) -> Iterator[tuple[str, Use]]:
    """Yield each schema a route uses, with the way it uses it.

    A schema inside another schema counts too.
    """
    schemas: dict[str, JSON] = document.get("components", {}).get("schemas", {})
    for name, use in _direct_uses(document):
        yield from _with_nested(name, use, schemas)


def _direct_uses(document: dict[str, Any]) -> Iterator[tuple[str, Use]]:
    """Yield each schema a route uses directly, with the way it uses it."""
    paths: dict[str, dict[str, Any]] = document.get("paths", {})
    for path, item in paths.items():
        for method, operation in item.items():
            if method.upper() not in ANY_METHOD:
                continue
            verb = method.upper()
            for name in _refs(operation.get("requestBody", {})):
                yield name, Use(verb, path, "request body")
            responses: dict[str, Any] = operation.get("responses", {})
            for status, response in responses.items():
                role: Role = (
                    "success response"
                    if status[0] in "23"
                    else "error response"
                )
                for name in _refs(response):
                    yield name, Use(verb, path, role)


def _with_nested(
    name: str, use: Use, schemas: dict[str, JSON]
) -> Iterator[tuple[str, Use]]:
    """Yield a used schema, then every schema inside it, with the use it shares.

    A schema that holds itself, at any depth, is not followed a second time.
    """
    yield name, use
    via = (*use.via, name)
    for child in _refs(schemas.get(name)):
        if child not in via:
            yield from _with_nested(child, replace(use, via=via), schemas)


def _refs(node: JSON) -> Iterator[str]:
    """Yield the schema names a piece of the document points at.

    Do not follow them.
    """
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith(REF_PREFIX):
            yield ref.removeprefix(REF_PREFIX)
        for value in node.values():
            yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)
