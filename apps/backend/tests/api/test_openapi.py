from enum import Enum
from typing import Any

import pytest

from app.core.security import SESSION_COOKIE_NAME
from app.main import app
from app.services.courses import CourseAction, UserAction
from app.services.entries import EntryAction
from app.services.queues import QueueAction
from app.services.schedules import ScheduleAction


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


@pytest.mark.parametrize(
    ("schema", "actions", "navigation"),
    [
        ("EntryLinksPublic", EntryAction, {"self", "queue"}),
        ("QueueLinksPublic", QueueAction, {"self", "course"}),
        ("ScheduleLinksPublic", ScheduleAction, {"self", "queue"}),
        ("CourseLinksPublic", CourseAction, {"self"}),
        ("CoursesLinksPublic", UserAction, {"self"}),
    ],
)
def test_links_have_one_link_for_each_action(
    schema: str, actions: type[Enum], navigation: set[str]
) -> None:
    links = app.openapi()["components"]["schemas"][schema]

    assert set(links["properties"]) == navigation | {
        action.value for action in actions
    }
    assert set(links["required"]) == set(links["properties"])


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
