import asyncio
import json
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
import time_machine
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_queue_changes
from app.core.entries import FieldSetting
from app.core.hours import HoursSource
from app.core.recurrence import Recurrence
from app.core.roles import Role
from app.core.security import SESSION_COOKIE_NAME, create_session_token
from app.db.changes import QueueChanges
from app.db.session import transaction
from app.main import app
from app.models.course import Course, CourseMember
from app.models.entry import Entry
from app.models.queue import Queue
from app.models.queue_schedule import QueueSchedule
from app.models.time_interval import TimeInterval
from app.models.user import User
from app.services.system import SYSTEM
from tests.build import open_queue, schedule_service
from tests.conftest import TEST_SETTINGS
from tests.links import without_links
from tests.logs import capture_lines, lines

DEFAULT_FIELDS = {
    "description": "required",
    "location": "off",
    "meeting_link": "off",
}
"""The field settings of a queue that nobody changed."""

CLOSED = {"open": False, "next_change": None}
"""Whether a queue with no hours is open, before staff open it."""


async def test_a_student_reads_a_queue_without_its_hours_source(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.student)
    queue = Queue(
        course_id=course_id, name="Lab", hours_source=HoursSource.calendar
    )
    db.add(queue)
    await db.commit()

    resp = await client.get(f"/api/v1/queues/{queue.id}")

    assert resp.status_code == 200
    assert without_links(resp.json()) == {
        "id": queue.id,
        "course_id": course_id,
        "name": "Lab",
        "fields": DEFAULT_FIELDS,
        **CLOSED,
        "role": "Student",
    }


@pytest.mark.parametrize("role", [Role.staff, Role.admin])
async def test_staff_read_a_queue_with_its_hours_source(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role
) -> None:
    course_id = await _sign_in_to_course(client, db, role)
    queue = Queue(
        course_id=course_id, name="Lab", hours_source=HoursSource.calendar
    )
    db.add(queue)
    await db.commit()

    resp = await client.get(f"/api/v1/queues/{queue.id}")

    assert resp.status_code == 200
    assert without_links(resp.json()) == {
        "id": queue.id,
        "course_id": course_id,
        "name": "Lab",
        "fields": DEFAULT_FIELDS,
        **CLOSED,
        "role": role.value,
        "hours_source": "calendar",
        "open_by_hours": False,
    }


async def test_a_non_member_does_not_read_a_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, None)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()

    resp = await client.get(f"/api/v1/queues/{queue.id}")

    assert resp.status_code == 403


async def test_reading_an_unknown_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_course(client, db, Role.student)

    resp = await client.get("/api/v1/queues/404")

    assert resp.status_code == 404


MEMBER_LINKS = {
    "entries": "GET /entries",
    "changes": "GET /changes",
    "schedules": "GET /schedules",
}

STAFF_LINKS = {**MEMBER_LINKS, "close": "POST /close"}

ADMIN_LINKS = {**STAFF_LINKS, "edit": "PATCH ", "delete": "DELETE "}


@pytest.mark.parametrize(
    ("role", "source", "expected"),
    [
        (Role.student, None, {**MEMBER_LINKS, "join": "POST /entries"}),
        (Role.staff, None, STAFF_LINKS),
        (
            Role.admin,
            None,
            {
                **ADMIN_LINKS,
                "add_schedule": "POST /schedules",
                "set_calendar": "PUT /calendar",
            },
        ),
        (
            Role.admin,
            HoursSource.schedules,
            {**ADMIN_LINKS, "add_schedule": "POST /schedules"},
        ),
        (
            Role.admin,
            HoursSource.calendar,
            {
                **ADMIN_LINKS,
                "read_calendar": "GET /calendar",
                "set_calendar": "PUT /calendar",
                "sync_calendar": "POST /calendar/sync",
                "delete_calendar": "DELETE /calendar",
            },
        ),
    ],
)
async def test_a_queue_links_to_what_the_reader_may_do_now(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    role: Role,
    source: HoursSource | None,
    expected: dict[str, str],
) -> None:
    course_id = await _sign_in_to_course(client, db, role)
    db.add(Queue(course_id=course_id, name="Office hours"))
    await db.flush()
    queue = open_queue(course_id)
    queue.hours_source = source
    db.add(queue)
    await db.commit()

    resp = await client.get(f"/api/v1/queues/{queue.id}")

    here = f"/api/v1/queues/{queue.id}"
    links = {
        "self": {"href": here, "method": "GET"},
        "course": {"href": f"/api/v1/courses/{course_id}", "method": "GET"},
    }
    for name, request in expected.items():
        method, suffix = request.split(" ")
        links[name] = {"href": here + suffix, "method": method}
    assert {k: v for k, v in resp.json()["links"].items() if v} == links


async def test_a_student_with_an_open_entry_is_not_offered_to_join(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.student)
    queue = open_queue(course_id)
    db.add(queue)
    await db.flush()
    user = (await db.execute(select(User))).scalar_one()
    db.add(Entry(queue_id=queue.id, student_id=user.id, description="A"))
    await db.commit()

    resp = await client.get(f"/api/v1/queues/{queue.id}")

    assert resp.json()["links"]["join"] is None
    assert resp.json()["links"]["entries"] is not None


@pytest.mark.parametrize(
    ("role", "offered"),
    [(Role.student, set()), (Role.staff, {"open"}), (Role.admin, {"open"})],
)
async def test_a_closed_queue_offers_only_to_open_it(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    role: Role,
    offered: set[str],
) -> None:
    course_id = await _sign_in_to_course(client, db, role)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()

    resp = await client.get(f"/api/v1/queues/{queue.id}")

    links = resp.json()["links"]
    assert {k for k in ("join", "open", "close") if links[k]} == offered


async def test_the_queues_of_a_course_link_to_it_and_to_their_actions(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.student)
    db.add(open_queue(course_id))
    await db.commit()

    resp = await client.get(f"/api/v1/courses/{course_id}/queues")

    assert resp.json()["links"] == {
        "self": {
            "href": f"/api/v1/courses/{course_id}/queues",
            "method": "GET",
        },
        "course": {"href": f"/api/v1/courses/{course_id}", "method": "GET"},
    }
    assert resp.json()["data"][0]["links"]["join"] is not None
    assert resp.json()["data"][0]["links"]["delete"] is None


async def test_a_new_queue_links_to_what_its_admin_may_do(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.admin)

    resp = await client.post(
        f"/api/v1/courses/{course_id}/queues", json={"name": "Lab"}
    )

    assert resp.json()["links"]["delete"] is not None
    assert resp.json()["links"]["join"] is None


async def test_a_member_lists_the_queues_of_their_course_by_name(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.student)
    other = Course(name="EECS 281", timezone="America/Detroit")
    db.add(other)
    await db.flush()
    office = Queue(course_id=course_id, name="Office")
    lab = Queue(course_id=course_id, name="lab")
    exam = Queue(course_id=course_id, name="Exam")
    db.add_all([office, lab, exam, Queue(course_id=other.id, name="Help")])
    await db.commit()

    resp = await client.get(f"/api/v1/courses/{course_id}/queues")

    assert resp.status_code == 200
    assert without_links(resp.json()["data"]) == [
        {
            "id": exam.id,
            "course_id": course_id,
            "name": "Exam",
            "fields": DEFAULT_FIELDS,
            **CLOSED,
        },
        {
            "id": lab.id,
            "course_id": course_id,
            "name": "lab",
            "fields": DEFAULT_FIELDS,
            **CLOSED,
        },
        {
            "id": office.id,
            "course_id": course_id,
            "name": "Office",
            "fields": DEFAULT_FIELDS,
            **CLOSED,
        },
    ]


async def test_a_non_member_does_not_list_queues(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, None)

    resp = await client.get(f"/api/v1/courses/{course_id}/queues")

    assert resp.status_code == 403


async def test_listing_the_queues_of_an_unknown_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_course(client, db, Role.student)

    resp = await client.get("/api/v1/courses/404/queues")

    assert resp.status_code == 404


async def test_an_admin_adds_a_queue_to_their_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.admin)

    resp = await client.post(
        f"/api/v1/courses/{course_id}/queues", json={"name": "  Lab "}
    )

    assert resp.status_code == 201
    queue = (await db.execute(select(Queue))).scalar_one()
    assert queue.course_id == course_id
    assert queue.name == "Lab"
    assert without_links(resp.json()) == {
        "id": queue.id,
        "course_id": course_id,
        "name": "Lab",
        "fields": DEFAULT_FIELDS,
        **CLOSED,
    }
    assert resp.headers["location"] == f"/api/v1/queues/{queue.id}"


@pytest.mark.parametrize("role", [Role.staff, Role.student, None])
async def test_only_an_admin_adds_a_queue(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role | None
) -> None:
    course_id = await _sign_in_to_course(client, db, role)

    resp = await client.post(
        f"/api/v1/courses/{course_id}/queues", json={"name": "Lab"}
    )

    assert resp.status_code == 403
    assert await _count(db, Queue) == 0


async def test_adding_a_queue_to_an_unknown_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_course(client, db, Role.admin)

    resp = await client.post("/api/v1/courses/404/queues", json={"name": "Lab"})

    assert resp.status_code == 404


@pytest.mark.parametrize("name", ["Lab", " Lab ", "lab"])
async def test_two_queues_in_a_course_do_not_share_a_name(
    client: httpx2.AsyncClient, db: AsyncSession, name: str
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.admin)
    db.add(Queue(course_id=course_id, name="Lab"))
    await db.commit()

    resp = await client.post(
        f"/api/v1/courses/{course_id}/queues", json={"name": name}
    )

    assert resp.status_code == 409
    assert await _count(db, Queue) == 1


async def test_queues_in_two_courses_can_share_a_name(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.admin)
    other = Course(name="EECS 281", timezone="America/Detroit")
    db.add(other)
    await db.flush()
    db.add(Queue(course_id=other.id, name="Lab"))
    await db.commit()

    resp = await client.post(
        f"/api/v1/courses/{course_id}/queues", json={"name": "Lab"}
    )

    assert resp.status_code == 201
    assert await _count(db, Queue) == 2


@pytest.mark.parametrize("name", ["", "   ", "x" * 201])
async def test_a_queue_needs_a_name(
    client: httpx2.AsyncClient, db: AsyncSession, name: str
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.admin)

    resp = await client.post(
        f"/api/v1/courses/{course_id}/queues", json={"name": name}
    )

    assert resp.status_code == 422
    assert await _count(db, Queue) == 0


NEW_FIELDS = {
    "description": "off",
    "location": "required",
    "meeting_link": "optional",
}
"""Field settings that differ from the default in every field."""


async def test_an_admin_sets_the_entry_fields_of_one_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.admin)
    changed = Queue(course_id=course_id, name="Lab")
    other = Queue(course_id=course_id, name="Office")
    db.add_all([changed, other])
    await db.commit()

    resp = await client.patch(
        f"/api/v1/queues/{changed.id}", json={"fields": NEW_FIELDS}
    )

    assert resp.status_code == 200
    assert resp.json()["fields"] == NEW_FIELDS
    read = await client.get(f"/api/v1/queues/{changed.id}")
    assert read.json()["fields"] == NEW_FIELDS
    unchanged = await client.get(f"/api/v1/queues/{other.id}")
    assert unchanged.json()["fields"] == DEFAULT_FIELDS


async def test_setting_the_entry_fields_does_not_change_an_open_entry(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.admin)
    queue = Queue(course_id=course_id, name="Lab")
    student = User(email="student@school.example")
    db.add_all([queue, student])
    await db.flush()
    entry = Entry(queue_id=queue.id, student_id=student.id, description="A")
    db.add(entry)
    await db.commit()
    before = await client.get(f"/api/v1/entries/{entry.id}")

    await client.patch(
        f"/api/v1/queues/{queue.id}", json={"fields": NEW_FIELDS}
    )

    after = await client.get(f"/api/v1/entries/{entry.id}")
    assert after.json() == before.json()


@pytest.mark.parametrize("role", [Role.staff, Role.student, None])
async def test_only_an_admin_changes_a_queue(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role | None
) -> None:
    course_id = await _sign_in_to_course(client, db, role)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()

    resp = await client.patch(
        f"/api/v1/queues/{queue.id}", json={"fields": NEW_FIELDS}
    )

    assert resp.status_code == 403
    await db.refresh(queue)
    assert queue.location_setting is FieldSetting.off


async def test_changing_an_unknown_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_course(client, db, Role.admin)

    resp = await client.patch("/api/v1/queues/404", json={"fields": NEW_FIELDS})

    assert resp.status_code == 404


async def test_a_change_to_a_queue_signals_it(
    client: httpx2.AsyncClient, db: AsyncSession, queue_changes: QueueChanges
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.admin)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()

    async with queue_changes.subscribe(queue.id) as signals:
        await client.patch(
            f"/api/v1/queues/{queue.id}", json={"fields": NEW_FIELDS}
        )

        await asyncio.wait_for(anext(signals), 2)


@pytest.mark.parametrize("role", [Role.staff, Role.admin])
async def test_staff_open_and_close_a_queue(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role
) -> None:
    course_id = await _sign_in_to_course(client, db, role)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()
    path = f"/api/v1/queues/{queue.id}"

    opened = await client.post(f"{path}/open")

    assert opened.status_code == 200
    assert opened.json()["open"] is True
    assert opened.json()["links"]["open"] is None
    assert opened.json()["links"]["close"] is not None
    assert (await client.get(path)).json()["open"] is True

    closed = await client.post(f"{path}/close")

    assert closed.status_code == 200
    assert closed.json()["open"] is False
    assert (await client.get(path)).json()["open"] is False


@pytest.mark.parametrize("action", ["open", "close"])
@pytest.mark.parametrize("role", [Role.student, None])
async def test_only_staff_open_and_close_a_queue(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    role: Role | None,
    action: str,
) -> None:
    course_id = await _sign_in_to_course(client, db, role)
    closed = Queue(course_id=course_id, name="Closed")
    opened = open_queue(course_id, "Opened")
    db.add_all([closed, opened])
    await db.commit()
    queue = closed if action == "open" else opened

    resp = await client.post(f"/api/v1/queues/{queue.id}/{action}")

    assert resp.status_code == 403


async def test_a_queue_does_not_open_or_close_twice(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.staff)
    closed = Queue(course_id=course_id, name="Closed")
    opened = open_queue(course_id, "Opened")
    db.add_all([closed, opened])
    await db.commit()
    paths = [
        f"/api/v1/queues/{closed.id}/close",
        f"/api/v1/queues/{opened.id}/open",
    ]

    statuses = [(await client.post(path)).status_code for path in paths]

    assert statuses == [409, 409]


@pytest.mark.parametrize("action", ["open", "close"])
async def test_opening_or_closing_an_unknown_queue(
    client: httpx2.AsyncClient, db: AsyncSession, action: str
) -> None:
    await _sign_in_to_course(client, db, Role.staff)

    resp = await client.post(f"/api/v1/queues/404/{action}")

    assert resp.status_code == 404


async def test_opening_and_closing_a_queue_signal_it(
    client: httpx2.AsyncClient, db: AsyncSession, queue_changes: QueueChanges
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.staff)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()

    async with queue_changes.subscribe(queue.id) as signals:
        for action in ("open", "close"):
            await client.post(f"/api/v1/queues/{queue.id}/{action}")

            await asyncio.wait_for(anext(signals), 2)


async def test_an_admin_deletes_a_queue_and_its_open_times(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.admin)
    deleted = Queue(course_id=course_id, name="Lab")
    kept = Queue(course_id=course_id, name="Office")
    db.add_all([deleted, kept])
    await db.commit()
    await _add_schedule(db, deleted.id)
    await _add_schedule(db, kept.id)
    db.expunge_all()

    resp = await client.delete(f"/api/v1/queues/{deleted.id}")

    assert resp.status_code == 204
    assert list(await db.scalars(select(Queue.id))) == [kept.id]
    assert set(await db.scalars(select(QueueSchedule.queue_id))) == {kept.id}
    assert set(await db.scalars(select(TimeInterval.queue_id))) == {kept.id}


@pytest.mark.parametrize("role", [Role.staff, Role.student, None])
async def test_only_an_admin_deletes_a_queue(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role | None
) -> None:
    course_id = await _sign_in_to_course(client, db, role)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()

    resp = await client.delete(f"/api/v1/queues/{queue.id}")

    assert resp.status_code == 403
    assert await _count(db, Queue) == 1


async def test_deleting_an_unknown_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_course(client, db, Role.admin)

    resp = await client.delete("/api/v1/queues/404")

    assert resp.status_code == 404


class FakeQueueChanges:
    """Stands in for the listener, with a set number of signals.

    The stream ends after the last signal. The test client reads a whole
    response before it returns, so a stream that does not end never returns.

    Attributes:
        subscribed: The queue of each subscription, in order.
    """

    def __init__(self, signals: int) -> None:
        self._signals = signals
        self.subscribed: list[int] = []

    @asynccontextmanager
    async def subscribe(
        self, queue_id: int
    ) -> AsyncGenerator[AsyncIterator[None]]:
        """Give the set number of signals, then end."""
        self.subscribed.append(queue_id)
        yield self._each()

    async def _each(self) -> AsyncIterator[None]:
        for _ in range(self._signals):
            yield None


async def test_a_member_watches_a_queue_and_hears_each_signal(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, Role.student)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()
    changes = FakeQueueChanges(signals=2)
    _use_changes(changes)

    resp = await client.get(f"/api/v1/queues/{queue.id}/changes")

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    assert changes.subscribed == [queue.id]
    assert _data(resp.text) == [{"queue_id": queue.id}] * 3


async def test_a_stream_writes_a_line_when_it_opens_and_when_it_ends(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    capture_lines(caplog)
    course_id = await _sign_in_to_course(client, db, Role.student)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()
    _use_changes(FakeQueueChanges(signals=2))

    resp = await client.get(f"/api/v1/queues/{queue.id}/changes")

    request_id = resp.headers["X-Request-ID"]
    opened, ended = lines(caplog)
    assert opened == opened | {
        "kind": "request",
        "request_id": request_id,
        "route": "/api/v1/queues/{queue_id}/changes",
        "status": 200,
        "queue_id": queue.id,
    }
    assert ended == ended | {
        "kind": "stream",
        "request_id": request_id,
        "events_sent": 3,
        "end": "server_shutdown",
    }


async def test_a_non_member_does_not_watch_a_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course_id = await _sign_in_to_course(client, db, None)
    queue = Queue(course_id=course_id, name="Lab")
    db.add(queue)
    await db.commit()
    changes = FakeQueueChanges(signals=0)
    _use_changes(changes)

    resp = await client.get(f"/api/v1/queues/{queue.id}/changes")

    assert resp.status_code == 403
    assert changes.subscribed == []


async def test_watching_an_unknown_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await _sign_in_to_course(client, db, Role.student)
    _use_changes(FakeQueueChanges(signals=0))

    resp = await client.get("/api/v1/queues/404/changes")

    assert resp.status_code == 404


def _use_changes(changes: FakeQueueChanges) -> None:
    """Make the app hear queue changes from a fake."""

    def use_fake() -> QueueChanges | FakeQueueChanges:
        return changes

    app.dependency_overrides[get_queue_changes] = use_fake


def _data(stream: str) -> list[object]:
    """Return the data of each event in a stream, decoded from JSON."""
    return [
        json.loads(line.removeprefix("data:"))
        for line in stream.splitlines()
        if line.startswith("data:")
    ]


async def _sign_in_to_course(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role | None
) -> int:
    """Add a course, and sign in as a user in it.

    Args:
        client: The client to sign in.
        db: The test database.
        role: The user's role in the course, or None for no role.

    Returns:
        The course's id.
    """
    course = Course(name="EECS 280", timezone="America/Detroit")
    user = User(email="tester@school.example")
    db.add_all([course, user])
    await db.flush()
    if role is not None:
        db.add(CourseMember(course_id=course.id, user_id=user.id, role=role))
    await db.commit()
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )
    return course.id


async def _add_schedule(db: AsyncSession, queue_id: int) -> None:
    """Add a schedule to a queue, with open times that have not started."""
    with time_machine.travel(datetime(2026, 12, 1, tzinfo=UTC)):
        async with transaction(db):
            await schedule_service(db).create(
                SYSTEM,
                queue_id,
                Recurrence(
                    rule="FREQ=WEEKLY;BYDAY=MO;COUNT=2",
                    starts_at=datetime.fromisoformat("2027-01-04T15:00:00"),
                    duration=timedelta(hours=1),
                ),
            )


async def _count(db: AsyncSession, model: type[Any]) -> int:
    """Return how many rows a model's table has."""
    count = await db.scalar(select(func.count()).select_from(model))
    assert count is not None
    return count
