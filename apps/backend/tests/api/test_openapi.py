from typing import Any

from app.core.security import SESSION_COOKIE_NAME
from app.main import app


def test_operation_ids_are_unique() -> None:
    operation_ids = [operation["operationId"] for operation in operations()]
    assert len(operation_ids) == len(set(operation_ids))


def test_operations_that_read_the_session_declare_401() -> None:
    signed_in = [
        operation for operation in operations() if reads_session(operation)
    ]

    assert signed_in
    for operation in signed_in:
        assert "401" in operation["responses"], operation["operationId"]


def test_operations_that_write_declare_403() -> None:
    writes = [
        operation
        for method, operation in operations_by_method()
        if method not in {"get", "head", "options"}
    ]

    assert writes
    for operation in writes:
        assert "403" in operation["responses"], operation["operationId"]


def operations() -> list[dict[str, Any]]:
    """List every operation in the schema the app serves."""
    return [
        operation
        for path in app.openapi()["paths"].values()
        for operation in path.values()
    ]


def operations_by_method() -> list[tuple[str, dict[str, Any]]]:
    """List every operation in the schema the app serves, with its method."""
    return [
        (method, operation)
        for path in app.openapi()["paths"].values()
        for method, operation in path.items()
    ]


def reads_session(operation: dict[str, Any]) -> bool:
    """Tell if an operation takes the session cookie."""
    return any(
        parameter["in"] == "cookie" and parameter["name"] == SESSION_COOKIE_NAME
        for parameter in operation.get("parameters", [])
    )
