import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hours import HoursSource
from app.core.ical import title_pattern
from app.core.roles import Role
from app.models.course import Course, CourseMember
from app.models.queue import Queue
from app.models.queue_calendar import QueueCalendar
from app.models.queue_schedule import QueueSchedule
from app.models.time_interval import TimeInterval
from app.models.user import User as UserRow
from app.services.calendars import CalendarService
from app.services.errors import (
    CalendarSyncError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.services.system import SYSTEM
from app.services.users import User, to_user
from tests.build import calendar_service
from tests.conftest import FakeCalendarFeed
from tests.ics import FEED_URL, event, feed

NOW = datetime(2027, 1, 4, 12, tzinfo=UTC)
"""Monday 4 January 2027, 07:00 in Detroit."""

IN_PERSON = title_pattern("in-person")

WEEKLY = event(
    "Office Hours IN-PERSON",
    "20270104T150000",
    "20270104T160000",
    "RRULE:FREQ=WEEKLY;COUNT=2",
)
"""Mon 4 and Mon 11 January, 20:00 to 21:00 UTC."""

ONE_OFF = event(
    "office hours in-person (exam review)", "20270106T180000", "20270106T200000"
)
"""Wed 6 January, 23:00 UTC to Thu 7 January, 01:00 UTC."""

REMOTE = event("Office Hours REMOTE", "20270105T150000", "20270105T160000")
"""Tue 5 January, 20:00 to 21:00 UTC."""

EXPONENTIAL = title_pattern("(a|aa)+$")
"""Takes exponential time on a long run of "a" that does not end the title."""

SLOW_TO_MATCH = event("a" * 60 + "b", "20270105T150000", "20270105T160000")
"""A title that `EXPONENTIAL` would take years to search."""


@pytest.fixture(autouse=True)
def clock() -> Iterator[time_machine.Traveller]:
    """Fix the clock at `NOW`, for a test to move on."""
    with time_machine.travel(NOW, tick=False) as clock:
        yield clock


async def test_an_admin_takes_open_times_from_the_matching_events(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY, ONE_OFF, REMOTE)

    calendar = await _service(db, calendar_feed).set(
        admin, queue_id, FEED_URL, IN_PERSON
    )

    assert await _open_times(db) == [
        (_utc(2027, 1, 4, 20), _utc(2027, 1, 4, 21)),
        (_utc(2027, 1, 6, 23), _utc(2027, 1, 7, 1)),
        (_utc(2027, 1, 11, 20), _utc(2027, 1, 11, 21)),
    ]
    assert calendar.pattern == "in-person"
    assert calendar.synced_at == NOW
    assert calendar.sync_error is None


async def test_events_that_overlap_or_touch_become_one_open_time(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(
        event("In-person (Ari)", "20270104T150000", "20270104T170000"),
        event("In-person (Bo)", "20270104T160000", "20270104T180000"),
        event("In-person (Cy)", "20270104T180000", "20270104T190000"),
        event("In-person (Di)", "20270104T200000", "20270104T210000"),
    )

    await _service(db, calendar_feed).set(admin, queue_id, FEED_URL, IN_PERSON)

    assert await _open_times(db) == [
        (_utc(2027, 1, 4, 20), _utc(2027, 1, 5, 0)),
        (_utc(2027, 1, 5, 1), _utc(2027, 1, 5, 2)),
    ]


async def test_a_sync_reads_eight_weeks_ahead(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(
        event(
            "In-person",
            "20270104T150000",
            "20270104T160000",
            "RRULE:FREQ=WEEKLY",
        )
    )

    await _service(db, calendar_feed).set(admin, queue_id, FEED_URL, IN_PERSON)

    times = await _open_times(db)
    assert len(times) == 8
    assert times[-1][0] == _utc(2027, 2, 22, 20)


async def test_setting_a_calendar_that_cannot_be_read_changes_nothing(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)

    with pytest.raises(CalendarSyncError):
        await _service(db, calendar_feed).set(
            admin, queue_id, FEED_URL, IN_PERSON
        )

    assert await _count(db, QueueCalendar) == 0


async def test_a_feed_that_is_not_a_calendar_cannot_be_read(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = b"<html>Sign in</html>"

    with pytest.raises(CalendarSyncError):
        await _service(db, calendar_feed).set(
            admin, queue_id, FEED_URL, IN_PERSON
        )


async def test_a_pattern_that_takes_too_long_fails_the_sync(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(SLOW_TO_MATCH)

    with pytest.raises(CalendarSyncError):
        await _service(db, calendar_feed).set(
            admin, queue_id, FEED_URL, EXPONENTIAL
        )

    assert await _count(db, QueueCalendar) == 0


async def test_other_work_runs_while_a_pattern_matches(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(SLOW_TO_MATCH)
    ticks = 0

    async def tick() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    ticker = asyncio.create_task(tick())
    with pytest.raises(CalendarSyncError):
        await _service(db, calendar_feed).set(
            admin, queue_id, FEED_URL, EXPONENTIAL
        )
    ticker.cancel()

    assert ticks > 10


async def test_a_queue_with_schedules_does_not_take_a_calendar(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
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
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)

    with pytest.raises(ConflictError):
        await _service(db, calendar_feed).set(
            admin, queue_id, FEED_URL, IN_PERSON
        )

    assert await _count(db, QueueCalendar) == 0


async def test_staff_do_not_set_a_calendar(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, staff = await _add_queue(db, Role.staff)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)

    with pytest.raises(PermissionDeniedError):
        await _service(db, calendar_feed).set(
            staff, queue_id, FEED_URL, IN_PERSON
        )


async def test_setting_a_calendar_on_an_unknown_queue(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    _, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)

    with pytest.raises(NotFoundError):
        await _service(db, calendar_feed).set(admin, 404, FEED_URL, IN_PERSON)


async def test_setting_a_calendar_again_replaces_it(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY, REMOTE)
    service = _service(db, calendar_feed)
    await service.set(admin, queue_id, FEED_URL, IN_PERSON)

    await service.set(admin, queue_id, FEED_URL, title_pattern("remote"))

    assert await _open_times(db) == [
        (_utc(2027, 1, 5, 20), _utc(2027, 1, 5, 21))
    ]
    assert await _count(db, QueueCalendar) == 1


async def test_a_sync_follows_the_calendar_and_keeps_ended_open_times(
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
    clock: time_machine.Traveller,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)
    service = _service(db, calendar_feed)
    await service.set(admin, queue_id, FEED_URL, IN_PERSON)
    clock.move_to(datetime(2027, 1, 5, 12, tzinfo=UTC))
    calendar_feed.feeds[FEED_URL] = feed(
        event(
            "In-person",
            "20270104T160000",
            "20270104T170000",
            "RRULE:FREQ=WEEKLY;COUNT=2",
        )
    )

    await service.sync(admin, queue_id)

    assert await _open_times(db) == [
        (_utc(2027, 1, 4, 20), _utc(2027, 1, 4, 21)),
        (_utc(2027, 1, 11, 21), _utc(2027, 1, 11, 22)),
    ]


async def test_a_sync_replaces_an_open_time_in_progress(
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
    clock: time_machine.Traveller,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(
        event("In-person", "20270104T150000", "20270104T160000")
    )
    service = _service(db, calendar_feed)
    await service.set(admin, queue_id, FEED_URL, IN_PERSON)
    clock.move_to(datetime(2027, 1, 4, 20, 30, tzinfo=UTC))
    calendar_feed.feeds[FEED_URL] = feed(
        event("In-person", "20270104T150000", "20270104T170000")
    )

    await service.sync(admin, queue_id)

    assert await _open_times(db) == [
        (_utc(2027, 1, 4, 20), _utc(2027, 1, 4, 22))
    ]


async def test_a_sync_leaves_out_what_an_ended_open_time_covers(
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
    clock: time_machine.Traveller,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(
        event("In-person", "20270104T150000", "20270104T160000")
    )
    service = _service(db, calendar_feed)
    await service.set(admin, queue_id, FEED_URL, IN_PERSON)
    clock.move_to(datetime(2027, 1, 4, 21, 30, tzinfo=UTC))
    calendar_feed.feeds[FEED_URL] = feed(
        event("In-person", "20270104T150000", "20270104T170000")
    )

    await service.sync(admin, queue_id)

    assert await _open_times(db) == [
        (_utc(2027, 1, 4, 20), _utc(2027, 1, 4, 21)),
        (_utc(2027, 1, 4, 21), _utc(2027, 1, 4, 22)),
    ]


async def test_a_failed_sync_keeps_the_open_times_and_the_error(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)
    service = _service(db, calendar_feed)
    await service.set(admin, queue_id, FEED_URL, IN_PERSON)
    before = await _open_times(db)
    del calendar_feed.feeds[FEED_URL]

    calendar = await service.sync(admin, queue_id)

    assert await _open_times(db) == before
    assert calendar.sync_error
    assert (await service.get(admin, queue_id)).sync_error


async def test_a_sync_that_works_clears_the_error(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)
    service = _service(db, calendar_feed)
    await service.set(admin, queue_id, FEED_URL, IN_PERSON)
    del calendar_feed.feeds[FEED_URL]
    await service.sync(admin, queue_id)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)

    calendar = await service.sync(admin, queue_id)

    assert calendar.sync_error is None


async def test_staff_do_not_sync_a_calendar(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)
    await _service(db, calendar_feed).set(admin, queue_id, FEED_URL, IN_PERSON)
    staff = await _add_member(db, queue_id, "staff@school.example", Role.staff)

    with pytest.raises(PermissionDeniedError):
        await _service(db, calendar_feed).sync(staff, queue_id)


async def test_syncing_a_queue_with_no_calendar(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)

    with pytest.raises(NotFoundError):
        await _service(db, calendar_feed).sync(admin, queue_id)


async def test_the_system_lists_the_queues_with_a_calendar(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    with_calendar, admin = await _add_queue(db, Role.admin)
    await _add_queue_to_course(db, with_calendar, "Remote")
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)
    service = _service(db, calendar_feed)
    await service.set(admin, with_calendar, FEED_URL, IN_PERSON)

    assert await service.queues_with_calendars(SYSTEM) == [with_calendar]


async def test_only_a_super_user_lists_the_queues_with_a_calendar(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    _, admin = await _add_queue(db, Role.admin)

    with pytest.raises(PermissionDeniedError):
        await _service(db, calendar_feed).queues_with_calendars(admin)


async def test_deleting_a_calendar_keeps_the_open_times_that_ended(
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
    clock: time_machine.Traveller,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)
    service = _service(db, calendar_feed)
    await service.set(admin, queue_id, FEED_URL, IN_PERSON)
    clock.move_to(datetime(2027, 1, 5, 12, tzinfo=UTC))

    await service.delete(admin, queue_id)

    assert await _count(db, QueueCalendar) == 0
    assert await _open_times(db) == [
        (_utc(2027, 1, 4, 20), _utc(2027, 1, 4, 21))
    ]


async def test_deleting_a_calendar_frees_the_queue(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)
    service = _service(db, calendar_feed)
    await service.set(admin, queue_id, FEED_URL, IN_PERSON)

    await service.delete(admin, queue_id)

    source = await db.scalar(
        select(Queue.hours_source).where(Queue.id == queue_id)
    )
    assert source is None


async def test_staff_do_not_delete_a_calendar(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)
    await _service(db, calendar_feed).set(admin, queue_id, FEED_URL, IN_PERSON)
    staff = await _add_member(db, queue_id, "staff@school.example", Role.staff)

    with pytest.raises(PermissionDeniedError):
        await _service(db, calendar_feed).delete(staff, queue_id)

    assert await _count(db, QueueCalendar) == 1


async def test_deleting_a_calendar_a_queue_does_not_have(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)

    with pytest.raises(NotFoundError):
        await _service(db, calendar_feed).delete(admin, queue_id)


async def test_staff_do_not_read_a_calendar(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    calendar_feed.feeds[FEED_URL] = feed(WEEKLY)
    await _service(db, calendar_feed).set(admin, queue_id, FEED_URL, IN_PERSON)
    staff = await _add_member(db, queue_id, "staff@school.example", Role.staff)

    with pytest.raises(PermissionDeniedError):
        await _service(db, calendar_feed).get(staff, queue_id)


async def test_reading_a_calendar_a_queue_does_not_have(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)

    with pytest.raises(NotFoundError):
        await _service(db, calendar_feed).get(admin, queue_id)


def _service(db: AsyncSession, feed: FakeCalendarFeed) -> CalendarService:
    """The calendar service, on the test database and fake feeds."""
    return calendar_service(db, feed)


async def _add_queue(db: AsyncSession, role: Role) -> tuple[int, User]:
    """Add a queue in a Detroit course, and a member with a role in it."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add(queue)
    await db.commit()
    member = await _add_member(db, queue.id, "member@school.example", role)
    return queue.id, member


async def _add_queue_to_course(
    db: AsyncSession, queue_id: int, name: str
) -> int:
    """Add another queue to the course of a queue. Return its id."""
    course_id = await db.scalar(
        select(Queue.course_id).where(Queue.id == queue_id)
    )
    assert course_id is not None
    queue = Queue(course_id=course_id, name=name)
    db.add(queue)
    await db.commit()
    return queue.id


async def _add_member(
    db: AsyncSession, queue_id: int, email: str, role: Role
) -> User:
    """Add a user with a role in a queue's course."""
    course_id = await db.scalar(
        select(Queue.course_id).where(Queue.id == queue_id)
    )
    assert course_id is not None
    row = UserRow(email=email)
    db.add(row)
    await db.flush()
    db.add(CourseMember(course_id=course_id, user_id=row.id, role=role))
    await db.commit()
    return to_user(row)


async def _open_times(db: AsyncSession) -> list[tuple[datetime, datetime]]:
    """Return every open time, in order."""
    rows = await db.execute(
        select(TimeInterval.start_time, TimeInterval.end_time).order_by(
            TimeInterval.start_time
        )
    )
    return list(rows.tuples())


async def _count(db: AsyncSession, model: type[QueueCalendar]) -> int:
    """Return how many rows a model's table has."""
    count = await db.scalar(select(func.count()).select_from(model))
    assert count is not None
    return count


def _utc(year: int, month: int, day: int, hour: int) -> datetime:
    """Return an hour, in UTC."""
    return datetime(year, month, day, hour, tzinfo=UTC)
