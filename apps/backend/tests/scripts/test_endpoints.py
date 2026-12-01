import importlib.util
from pathlib import Path
from typing import Any

import pytest

from app.schemas.link import LinkPublic
from scripts.endpoints import render


def test_each_operation_gets_a_function_that_fills_in_its_path(
    tmp_path: Path,
) -> None:
    functions = _run(
        {
            "/courses/{course_id}/members/{user_id}": {
                "delete": _operation(
                    "remove_member",
                    _parameter("user_id", "path"),
                    _parameter("course_id", "path"),
                )
            },
            "/courses": {"get": _operation("list_courses")},
        },
        tmp_path,
    )

    assert functions["remove_member"](course_id=7, user_id=3) == LinkPublic(
        href="/courses/7/members/3", method="DELETE"
    )
    assert functions["list_courses"]() == LinkPublic(
        href="/courses", method="GET"
    )


def test_a_query_parameter_is_added_only_when_it_is_set(
    tmp_path: Path,
) -> None:
    functions = _run(
        {
            "/entries/{entry_id}/events": {
                "get": _operation(
                    "list_events",
                    _parameter("entry_id", "path"),
                    _parameter("cursor", "query", kind="string"),
                )
            }
        },
        tmp_path,
    )

    first = functions["list_events"](entry_id=4)
    later = functions["list_events"](entry_id=4, cursor="a b")
    assert first.href == "/entries/4/events"
    assert later.href == "/entries/4/events?cursor=a+b"


def test_a_parameter_of_another_type_is_refused() -> None:
    schema = {
        "paths": {
            "/files/{name}": {
                "get": _operation(
                    "read_file", _parameter("name", "path", kind="array")
                )
            }
        }
    }

    with pytest.raises(ValueError, match="name"):
        render(schema)


def _run(paths: dict[str, Any], folder: Path) -> dict[str, Any]:
    """Render the link functions of some paths, and load the module."""
    source = folder / "endpoints.py"
    source.write_text(render({"paths": paths}))
    spec = importlib.util.spec_from_file_location("endpoints", source)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return vars(module)


def _operation(name: str, *parameters: dict[str, Any]) -> dict[str, Any]:
    """Return an operation with a name and parameters."""
    return {"operationId": name, "parameters": list(parameters)}


def _parameter(
    name: str, where: str, *, kind: str = "integer"
) -> dict[str, Any]:
    """Return a parameter with a name, a place, and a type."""
    return {"name": name, "in": where, "schema": {"type": kind}}
