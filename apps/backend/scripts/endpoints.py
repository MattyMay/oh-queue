"""Render a link function for each operation of the API, as Python.

`scripts.openapi` writes the result to `app/schemas/endpoints.py`, and
checks that the file is current. Each function takes the operation's path
parameters, and its query parameters when it has any, and returns the
operation's link.
"""

import re
from typing import Any

ENDPOINTS = "app/schemas/endpoints.py"

_TYPES = {"integer": "int", "string": "str", "boolean": "bool"}

_HEADER = '''"""The link to each operation of the API.

Do not edit. `npm run generate` writes it from the OpenAPI schema.
"""
'''


def render(schema: dict[str, Any]) -> str:
    """Return the module of link functions for an OpenAPI schema.

    Args:
        schema: The OpenAPI schema.

    Returns:
        The module's source, formatted as `ruff format` formats it.

    Raises:
        ValueError: A parameter has a type the module cannot take.
    """
    operations = sorted(
        (operation["operationId"], method.upper(), path, operation)
        for path, methods in schema["paths"].items()
        for method, operation in methods.items()
    )
    functions = [
        _function(name, method, path, operation)
        for name, method, path, operation in operations
    ]
    queries = any(_parameters(op, "query") for *_, op in operations)
    imports = ["from app.schemas.link import LinkPublic"]
    if queries:
        imports.insert(0, "from urllib.parse import urlencode\n")
        functions.append(_QUERY)
    return "\n\n".join([_HEADER + "\n" + "\n".join(imports) + "\n", *functions])


_QUERY = '''def _query(**values: object) -> str:
    """Return the query string of the values that are set, or nothing."""
    pairs = {key: value for key, value in values.items() if value is not None}
    return f"?{urlencode(pairs)}" if pairs else ""
'''


def _function(
    name: str, method: str, path: str, operation: dict[str, Any]
) -> str:
    """Return the source of the link function of one operation."""
    in_path = _parameters(operation, "path")
    in_query = _parameters(operation, "query")
    names = re.findall(r"{(\w+)}", path)
    in_path.sort(key=lambda parameter: names.index(parameter["name"]))
    arguments = [f"{p['name']}: {_type(p)}" for p in in_path]
    arguments += [
        f"{p['name']}: {_type(p)}"
        if p.get("required")
        else f"{p['name']}: {_type(p)} | None = None"
        for p in in_query
    ]
    signature = f"*, {', '.join(arguments)}" if arguments else ""
    href = f'f"{path}"' if in_path else f'"{path}"'
    if in_query:
        values = ", ".join(f"{p['name']}={p['name']}" for p in in_query)
        href = f"{href} + _query({values})"
    return (
        f"def {name}({signature}) -> LinkPublic:\n"
        f'    """Link to `{method} {path}`."""\n'
        f"    return LinkPublic(\n"
        f"        href={href},\n"
        f'        method="{method}",\n'
        f"    )\n"
    )


def _parameters(operation: dict[str, Any], where: str) -> list[dict[str, Any]]:
    """Return the parameters of an operation that are in a place."""
    return [p for p in operation.get("parameters", []) if p["in"] == where]


def _type(parameter: dict[str, Any]) -> str:
    """Return the Python type of a parameter.

    Raises:
        ValueError: The parameter has no type the module can take.
    """
    kind = parameter.get("schema", {}).get("type")
    if kind not in _TYPES:
        msg = f"Parameter {parameter['name']} has the type {kind}"
        raise ValueError(msg)
    return _TYPES[kind]
