import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
import time_machine
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.recurrence import Recurrence
from app.core.roles import Role
from app.core.security import SESSION_COOKIE_NAME, create_session_token
from app.db.changes import QueueChanges
from app.db.session import transaction
from app.models.course import Course, CourseMember
from app.models.queue import Queue
from app.models.queue_schedule import QueueSchedule
from app.models.time_interval import TimeInterval
from app.models.user import User
from app.services.system import SYSTEM
from tests.build import schedule_service
from tests.conftest import TEST_SETTINGS
from tests.links import without_links

BODY = {
    "rule": "FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4",
    "starts_at": "2027-01-04T15:00:00",
    "duration": "PT1H",
}
"""Mon 4, Wed 6, Mon 11, Wed 13 January 2027, 15:00 to 16:00 in Detroit."""


@pytest.fixture(autouse=True)
def _before_the_schedules() -> Iterator[None]:
    """Fix the clock before every occurrence in these tests."""
    with time_machine.travel(datetime(2026, 12, 1, tzinfo=UTC)):
        yield


async def test_a_member_lists_the_schedules_of_a_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.student)
    later = await _add_schedule(db, queue_id, "2027-01-04T17:00:00")
    earlier = await _add_schedule(db, queue_id, "2027-01-04T15:00:00")

    resp = await client.get(f"/api/v1/queues/{queue_id}/schedules")

    assert resp.status_code == 200
    assert without_links(resp.json()["data"]) == [
        {**BODY, "id": earlier, "queue_id": queue_id},
        {
            **BODY,
            "id": later,
            "queue_id": queue_id,
            "starts_at": "2027-01-04T17:00:00",
        },
    ]


async def test_a_non_member_does_not_list_schedules(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, None)

    resp = await client.get(f"/api/v1/queues/{queue_id}/schedules")

    assert resp.status_code == 403


async def test_listing_the_schedules_of_an_unknown_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.get("/api/v1/queues/404/schedules")

    assert resp.status_code == 404


async def test_a_member_reads_a_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.student)
    schedule_id = await _add_schedule(db, queue_id, "2027-01-04T15:00:00")

    resp = await client.get(f"/api/v1/schedules/{schedule_id}")

    assert resp.status_code == 200
    assert without_links(resp.json()) == {
        **BODY,
        "id": schedule_id,
        "queue_id": queue_id,
    }


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (Role.student, {}),
        (Role.staff, {}),
        (Role.admin, {"change": "PUT", "delete": "DELETE"}),
    ],
)
async def test_a_schedule_links_to_what_the_reader_may_do(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    role: Role,
    expected: dict[str, str],
) -> None:
    queue_id = await _sign_in_to_queue(client, db, role)
    await _add_schedule(db, queue_id, "2027-01-04T15:00:00")
    schedule_id = await _add_schedule(db, queue_id, "2027-01-04T17:00:00")

    resp = await client.get(f"/api/v1/schedules/{schedule_id}")

    here = f"/api/v1/schedules/{schedule_id}"
    assert {k: v for k, v in resp.json()["links"].items() if v} == {
        "self": {"href": here, "method": "GET"},
        "queue": {"href": f"/api/v1/queues/{queue_id}", "method": "GET"},
        **{
            name: {"href": here, "method": method}
            for name, method in expected.items()
        },
    }


async def test_the_schedules_of_a_queue_link_to_it(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.student)

    resp = await client.get(f"/api/v1/queues/{queue_id}/schedules")

    assert resp.json()["links"] == {
        "self": {
            "href": f"/api/v1/queues/{queue_id}/schedules",
            "method": "GET",
        },
        "queue": {"href": f"/api/v1/queues/{queue_id}", "method": "GET"},
    }


async def test_a_non_member_does_not_read_a_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, None)
    schedule_id = await _add_schedule(db, queue_id, "2027-01-04T15:00:00")

    resp = await client.get(f"/api/v1/schedules/{schedule_id}")

    assert resp.status_code == 403


async def test_reading_an_unknown_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.get("/api/v1/schedules/404")

    assert resp.status_code == 404


async def test_an_admin_adds_a_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.post(f"/api/v1/queues/{queue_id}/schedules", json=BODY)

    assert resp.status_code == 201
    schedule = (await db.execute(select(QueueSchedule))).scalar_one()
    assert without_links(resp.json()) == {
        **BODY,
        "id": schedule.id,
        "queue_id": queue_id,
    }
    assert resp.headers["location"] == f"/api/v1/schedules/{schedule.id}"
    assert await _count(db, TimeInterval) == 4


async def test_staff_do_not_add_a_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.staff)

    resp = await client.post(f"/api/v1/queues/{queue_id}/schedules", json=BODY)

    assert resp.status_code == 403
    assert await _count(db, QueueSchedule) == 0


async def test_adding_a_schedule_to_an_unknown_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.post("/api/v1/queues/404/schedules", json=BODY)

    assert resp.status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"rule": "FREQ=WEEKLY"},
        {"rule": "FREQ=SOMETIMES"},
        {"starts_at": "2027-01-04T15:00:00-05:00"},
        {"duration": "PT0S"},
        {"rule": None},
    ],
)
async def test_a_new_schedule_needs_a_valid_recurrence(
    client: httpx2.AsyncClient, db: AsyncSession, change: dict[str, Any]
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    body = {key: value for key, value in {**BODY, **change}.items() if value}

    resp = await client.post(f"/api/v1/queues/{queue_id}/schedules", json=body)

    assert resp.status_code == 422
    assert await _count(db, QueueSchedule) == 0


async def test_a_new_schedule_does_not_overlap_another_open_time(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    await _add_schedule(db, queue_id, "2027-01-04T15:30:00")

    resp = await client.post(f"/api/v1/queues/{queue_id}/schedules", json=BODY)

    assert resp.status_code == 409
    assert await _count(db, QueueSchedule) == 1


async def test_an_admin_changes_a_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    schedule_id = await _add_schedule(db, queue_id, "2027-01-04T15:00:00")
    body = {**BODY, "starts_at": "2027-01-04T16:00:00", "duration": "PT2H"}

    resp = await client.put(f"/api/v1/schedules/{schedule_id}", json=body)

    assert resp.status_code == 200
    assert without_links(resp.json()) == {
        **body,
        "id": schedule_id,
        "queue_id": queue_id,
    }
    starts = await db.scalars(
        select(TimeInterval.start_time).order_by(TimeInterval.start_time)
    )
    assert next(iter(starts)) == datetime(2027, 1, 4, 21, tzinfo=UTC)


async def test_staff_do_not_change_a_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.staff)
    schedule_id = await _add_schedule(db, queue_id, "2027-01-04T15:00:00")
    body = {**BODY, "starts_at": "2027-01-04T16:00:00"}

    resp = await client.put(f"/api/v1/schedules/{schedule_id}", json=body)

    assert resp.status_code == 403


async def test_changing_an_unknown_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.put("/api/v1/schedules/404", json=BODY)

    assert resp.status_code == 404


async def test_a_changed_schedule_needs_a_valid_recurrence(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    schedule_id = await _add_schedule(db, queue_id, "2027-01-04T15:00:00")

    resp = await client.put(
        f"/api/v1/schedules/{schedule_id}",
        json={**BODY, "rule": "FREQ=WEEKLY"},
    )

    assert resp.status_code == 422


async def test_a_changed_schedule_does_not_overlap_another_open_time(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    schedule_id = await _add_schedule(db, queue_id, "2027-01-04T15:00:00")
    await _add_schedule(db, queue_id, "2027-01-04T17:00:00")

    resp = await client.put(
        f"/api/v1/schedules/{schedule_id}",
        json={**BODY, "starts_at": "2027-01-04T16:30:00"},
    )

    assert resp.status_code == 409


async def test_an_admin_deletes_a_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    schedule_id = await _add_schedule(db, queue_id, "2027-01-04T15:00:00")

    resp = await client.delete(f"/api/v1/schedules/{schedule_id}")

    assert resp.status_code == 204
    assert await _count(db, QueueSchedule) == 0


async def test_staff_do_not_delete_a_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.staff)
    schedule_id = await _add_schedule(db, queue_id, "2027-01-04T15:00:00")

    resp = await client.delete(f"/api/v1/schedules/{schedule_id}")

    assert resp.status_code == 403
    assert await _count(db, QueueSchedule) == 1


async def test_deleting_an_unknown_schedule(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.delete("/api/v1/schedules/404")

    assert resp.status_code == 404


async def test_each_change_to_the_schedules_signals_the_queue(
    client: httpx2.AsyncClient, db: AsyncSession, queue_changes: QueueChanges
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)

    async with queue_changes.subscribe(queue_id) as signals:
        added = await client.post(
            f"/api/v1/queues/{queue_id}/schedules", json=BODY
        )
        await asyncio.wait_for(anext(signals), 2)

        self_link = added.json()["links"]["self"]["href"]
        changed = await client.put(self_link, json=BODY)
        assert changed.status_code == 200
        await asyncio.wait_for(anext(signals), 2)

        await client.delete(self_link)
        await asyncio.wait_for(anext(signals), 2)


async def _sign_in_to_queue(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role | None
) -> int:
    """Add a queue in a Detroit course, and sign in as a user in it.

    Args:
        client: The client to sign in.
        db: The test database.
        role: The user's role in the course, or None for no role.

    Returns:
        The queue's id.
    """
    course = Course(name="EECS 280", timezone="America/Detroit")
    user = User(email="tester@school.example")
    db.add_all([course, user])
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add(queue)
    if role is not None:
        db.add(CourseMember(course_id=course.id, user_id=user.id, role=role))
    await db.commit()
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )
    return queue.id


async def _add_schedule(db: AsyncSession, queue_id: int, starts_at: str) -> int:
    """Add a schedule like `BODY` to a queue, from another start time."""
    async with transaction(db):
        schedule = await schedule_service(db).create(
            SYSTEM,
            queue_id,
            Recurrence(
                rule=BODY["rule"],
                starts_at=datetime.fromisoformat(starts_at),
                duration=timedelta(hours=1),
            ),
        )
    return schedule.id


async def _count(db: AsyncSession, model: type[Any]) -> int:
    """Return how many rows a model's table has."""
    count = await db.scalar(select(func.count()).select_from(model))
    assert count is not None
    return count
