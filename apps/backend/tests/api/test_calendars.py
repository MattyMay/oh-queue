from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
import time_machine
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hours import HoursSource
from app.core.roles import Role
from app.core.security import SESSION_COOKIE_NAME, create_session_token
from app.models.course import Course, CourseMember
from app.models.queue import Queue
from app.models.queue_calendar import QueueCalendar
from app.models.queue_schedule import QueueSchedule
from app.models.time_interval import TimeInterval
from app.models.user import User
from tests.conftest import TEST_SETTINGS, FakeCalendarFeed
from tests.ics import FEED_URL, event, feed
from tests.links import without_links

BODY = {"url": FEED_URL, "pattern": "in-person"}

OFFICE_HOURS = feed(
    event(
        "Office Hours IN-PERSON",
        "20270104T150000",
        "20270104T160000",
        "RRULE:FREQ=WEEKLY;COUNT=2",
    ),
    event("Office Hours REMOTE", "20270105T150000", "20270105T160000"),
)
"""In person on Mon 4 and Mon 11 January, and remote on Tue 5 January."""


@pytest.fixture(autouse=True)
def _monday_morning() -> Iterator[None]:
    """Fix the clock at Monday 4 January 2027, 12:00 UTC."""
    with time_machine.travel(datetime(2027, 1, 4, 12, tzinfo=UTC), tick=False):
        yield


async def test_an_admin_takes_a_queues_open_times_from_a_calendar(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    calendar_feed.feeds[FEED_URL] = OFFICE_HOURS

    resp = await client.put(_url(queue_id), json=BODY)

    assert resp.status_code == 200
    assert without_links(resp.json()) == {
        "queue_id": queue_id,
        "pattern": "in-person",
        "synced_at": "2027-01-04T12:00:00Z",
        "sync_error": None,
    }
    assert await _count(db, TimeInterval) == 2


@pytest.mark.parametrize(
    "url",
    [
        FEED_URL.replace("https:", "http:"),
        "https://example.com/basic.ics",
        "https://calendar.google.com.example.com/basic.ics",
        "https://169.254.169.254/latest/meta-data",
        "not a url",
    ],
)
async def test_a_calendar_needs_an_https_url_on_google_calendar(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
    url: str,
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    calendar_feed.feeds[url] = OFFICE_HOURS

    resp = await client.put(_url(queue_id), json={**BODY, "url": url})

    assert resp.status_code == 422
    assert await _count(db, QueueCalendar) == 0


@pytest.mark.parametrize("pattern", ["", "   ", "office (hours", "x" * 201])
async def test_a_calendar_needs_a_valid_pattern(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
    pattern: str,
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    calendar_feed.feeds[FEED_URL] = OFFICE_HOURS

    resp = await client.put(_url(queue_id), json={**BODY, "pattern": pattern})

    assert resp.status_code == 422
    assert await _count(db, QueueCalendar) == 0


async def test_a_calendar_that_cannot_be_read_is_not_set(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.put(_url(queue_id), json=BODY)

    assert resp.status_code == 502
    assert await _count(db, QueueCalendar) == 0


async def test_a_queue_with_schedules_does_not_take_a_calendar(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    await db.execute(
        update(Queue)
        .where(Queue.id == queue_id)
        .values(hours_source=HoursSource.schedules)
    )
    db.add(
        QueueSchedule(
            queue_id=queue_id,
            rule="FREQ=DAILY;COUNT=1",
            starts_at=datetime(2027, 1, 5, 9),  # noqa: DTZ001
            duration=timedelta(hours=1),
        )
    )
    await db.commit()
    calendar_feed.feeds[FEED_URL] = OFFICE_HOURS

    resp = await client.put(_url(queue_id), json=BODY)

    assert resp.status_code == 409


async def test_staff_do_not_set_a_calendar(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.staff)
    calendar_feed.feeds[FEED_URL] = OFFICE_HOURS

    resp = await client.put(_url(queue_id), json=BODY)

    assert resp.status_code == 403
    assert await _count(db, QueueCalendar) == 0


async def test_setting_a_calendar_on_an_unknown_queue(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
) -> None:
    await _sign_in_to_queue(client, db, Role.admin)
    calendar_feed.feeds[FEED_URL] = OFFICE_HOURS

    resp = await client.put(_url(404), json=BODY)

    assert resp.status_code == 404


async def test_an_admin_reads_a_calendar_without_its_url(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    await _add_calendar(db, queue_id)

    resp = await client.get(_url(queue_id))

    assert resp.status_code == 200
    assert without_links(resp.json()) == {
        "queue_id": queue_id,
        "pattern": "in-person",
        "synced_at": None,
        "sync_error": None,
    }


async def test_a_calendar_links_to_itself_and_its_queue(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    await _add_calendar(db, queue_id)

    resp = await client.get(_url(queue_id))

    assert resp.json()["links"] == {
        "self": {"href": _url(queue_id), "method": "GET"},
        "queue": {"href": f"/api/v1/queues/{queue_id}", "method": "GET"},
    }


async def test_staff_do_not_read_a_calendar(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.staff)
    await _add_calendar(db, queue_id)

    resp = await client.get(_url(queue_id))

    assert resp.status_code == 403


async def test_reading_a_calendar_a_queue_does_not_have(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.get(_url(queue_id))

    assert resp.status_code == 404


async def test_an_admin_syncs_a_calendar(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    await _add_calendar(db, queue_id)
    calendar_feed.feeds[FEED_URL] = OFFICE_HOURS

    resp = await client.post(f"{_url(queue_id)}/sync")

    assert resp.status_code == 200
    assert resp.json()["synced_at"] == "2027-01-04T12:00:00Z"
    assert await _count(db, TimeInterval) == 2


async def test_a_sync_that_fails_answers_502_and_keeps_the_error(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    await _add_calendar(db, queue_id)

    resp = await client.post(f"{_url(queue_id)}/sync")

    assert resp.status_code == 502
    assert (await client.get(_url(queue_id))).json()["sync_error"]


async def test_staff_do_not_sync_a_calendar(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.staff)
    await _add_calendar(db, queue_id)
    calendar_feed.feeds[FEED_URL] = OFFICE_HOURS

    resp = await client.post(f"{_url(queue_id)}/sync")

    assert resp.status_code == 403
    assert await _count(db, TimeInterval) == 0


async def test_syncing_a_calendar_a_queue_does_not_have(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.post(f"{_url(queue_id)}/sync")

    assert resp.status_code == 404


async def test_an_admin_deletes_a_calendar(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)
    await _add_calendar(db, queue_id)

    resp = await client.delete(_url(queue_id))

    assert resp.status_code == 204
    assert await _count(db, QueueCalendar) == 0


async def test_staff_do_not_delete_a_calendar(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.staff)
    await _add_calendar(db, queue_id)

    resp = await client.delete(_url(queue_id))

    assert resp.status_code == 403
    assert await _count(db, QueueCalendar) == 1


async def test_deleting_a_calendar_a_queue_does_not_have(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    queue_id = await _sign_in_to_queue(client, db, Role.admin)

    resp = await client.delete(_url(queue_id))

    assert resp.status_code == 404


def _url(queue_id: int) -> str:
    """Return the address of a queue's calendar."""
    return f"/api/v1/queues/{queue_id}/calendar"


async def _sign_in_to_queue(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role
) -> int:
    """Add a queue in a Detroit course, and sign in with a role in it.

    Returns:
        The queue's id.
    """
    course = Course(name="EECS 280", timezone="America/Detroit")
    user = User(email="tester@school.example")
    db.add_all([course, user])
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add_all(
        [queue, CourseMember(course_id=course.id, user_id=user.id, role=role)]
    )
    await db.commit()
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )
    return queue.id


async def _add_calendar(db: AsyncSession, queue_id: int) -> None:
    """Give a queue a calendar like `BODY` that has not synced."""
    await db.execute(
        update(Queue)
        .where(Queue.id == queue_id)
        .values(hours_source=HoursSource.calendar)
    )
    db.add(QueueCalendar(queue_id=queue_id, **BODY))
    await db.commit()


async def _count(
    db: AsyncSession, model: type[QueueCalendar] | type[TimeInterval]
) -> int:
    """Return how many rows a model's table has."""
    count = await db.scalar(select(func.count()).select_from(model))
    assert count is not None
    return count
