from typing import Any

from app.core.entries import EntryAction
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


def test_an_entry_has_a_link_for_each_action() -> None:
    schema = app.openapi()["components"]["schemas"]["EntryLinksPublic"]

    assert set(schema["properties"]) == {"self", "queue"} | {
        action.value for action in EntryAction
    }
    assert set(schema["required"]) == set(schema["properties"])


def operations() -> list[dict[str, Any]]:
    """List every operation in the schema the app serves."""
    return [
        operation
        for path in app.openapi()["paths"].values()
        for operation in path.values()
    ]


def reads_session(operation: dict[str, Any]) -> bool:
    """Tell if an operation takes the session cookie."""
    return any(
        parameter["in"] == "cookie" and parameter["name"] == SESSION_COOKIE_NAME
        for parameter in operation.get("parameters", [])
    )
