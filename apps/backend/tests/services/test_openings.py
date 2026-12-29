"""When a queue is open, from its hours and from what staff set by hand."""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ical import title_pattern
from app.core.recurrence import Recurrence
from app.db.changes import QueueChanges
from app.models.course import Course
from app.models.queue import Queue
from app.models.time_interval import TimeInterval
from app.services.calendars import CalendarService
from app.services.errors import ConflictError
from app.services.queues import QueueForStaff
from app.services.system import SYSTEM
from tests.build import calendar_service, queue_service, schedule_service
from tests.conftest import FakeCalendarFeed
from tests.ics import FEED_URL, event, feed

type Hours = list[tuple[datetime, datetime]]


def _at(hour: int, minute: int = 0, *, day: int = 4) -> datetime:
    """Return a time in January 2027, in UTC."""
    return datetime(2027, 1, day, hour, minute, tzinfo=UTC)


TWO_DAYS: Hours = [
    (_at(13), _at(15)),
    (_at(13, day=5), _at(15, day=5)),
]
"""13:00 to 15:00 on 4 and 5 January."""


@pytest.fixture(autouse=True)
def clock() -> Iterator[time_machine.Traveller]:
    """Stop the clock on 4 January, before every open time."""
    with time_machine.travel(_at(9), tick=False) as clock:
        yield clock


@pytest.mark.parametrize(
    ("now", "is_open", "next_change"),
    [
        (_at(12, 59), False, _at(13)),
        (_at(13), True, _at(15)),
        (_at(14, 59), True, _at(15)),
        (_at(15), False, _at(13, day=5)),
        (_at(15, day=5), False, None),
    ],
)
async def test_the_hours_open_and_close_a_queue(
    db: AsyncSession,
    clock: time_machine.Traveller,
    now: datetime,
    *,
    is_open: bool,
    next_change: datetime | None,
) -> None:
    queue_id = await _add_queue(db, TWO_DAYS)
    clock.move_to(now)

    queue = await _read(db, queue_id)

    assert (queue.open, queue.next_change) == (is_open, next_change)


async def test_a_cancelled_open_time_does_not_open_a_queue(
    db: AsyncSession, clock: time_machine.Traveller
) -> None:
    queue_id = await _add_queue(db, [])
    db.add(
        TimeInterval(
            queue_id=queue_id,
            start_time=_at(13),
            end_time=_at(15),
            cancelled=True,
        )
    )
    await db.commit()
    clock.move_to(_at(14))

    queue = await _read(db, queue_id)

    assert (queue.open, queue.next_change) == (False, None)


async def test_a_queue_stays_open_between_open_times_that_touch(
    db: AsyncSession, clock: time_machine.Traveller
) -> None:
    queue_id = await _add_queue(db, [(_at(13), _at(15)), (_at(15), _at(17))])
    clock.move_to(_at(14))

    assert (await _read(db, queue_id)).next_change == _at(17)


async def test_a_queue_with_no_hours_stays_as_staff_set_it(
    db: AsyncSession, clock: time_machine.Traveller
) -> None:
    queue_id = await _add_queue(db, [])
    assert not (await _read(db, queue_id)).open

    await queue_service(db).open(SYSTEM, queue_id)
    clock.shift(timedelta(days=30))

    queue = await _read(db, queue_id)
    assert (queue.open, queue.next_change) == (True, None)

    await queue_service(db).close(SYSTEM, queue_id)

    assert not (await _read(db, queue_id)).open


async def test_a_queue_opened_early_closes_when_its_hours_end(
    db: AsyncSession, clock: time_machine.Traveller
) -> None:
    queue_id = await _add_queue(db, TWO_DAYS)
    clock.move_to(_at(12, 50))

    await queue_service(db).open(SYSTEM, queue_id)

    queue = await _read(db, queue_id)
    assert (queue.open, queue.open_by_hours) == (True, False)
    assert queue.next_change == _at(15)
    clock.move_to(_at(14))
    assert (await _read(db, queue_id)).open
    clock.move_to(_at(15))
    assert not (await _read(db, queue_id)).open


async def test_a_queue_closed_early_opens_with_its_next_hours(
    db: AsyncSession, clock: time_machine.Traveller
) -> None:
    queue_id = await _add_queue(db, TWO_DAYS)
    clock.move_to(_at(14))

    await queue_service(db).close(SYSTEM, queue_id)

    queue = await _read(db, queue_id)
    assert (queue.open, queue.open_by_hours) == (False, True)
    assert queue.next_change == _at(13, day=5)
    clock.move_to(_at(16))
    assert not (await _read(db, queue_id)).open
    clock.move_to(_at(13, day=5))
    assert (await _read(db, queue_id)).open


async def test_a_queue_closed_early_stays_closed_through_a_time_that_touches(
    db: AsyncSession, clock: time_machine.Traveller
) -> None:
    queue_id = await _add_queue(db, [(_at(13), _at(15)), (_at(15), _at(17))])
    clock.move_to(_at(14))

    await queue_service(db).close(SYSTEM, queue_id)

    clock.move_to(_at(16))
    assert not (await _read(db, queue_id)).open


async def test_a_queue_opened_again_in_its_hours_closes_when_they_end(
    db: AsyncSession, clock: time_machine.Traveller
) -> None:
    queue_id = await _add_queue(db, TWO_DAYS)
    clock.move_to(_at(14))
    await queue_service(db).close(SYSTEM, queue_id)

    await queue_service(db).open(SYSTEM, queue_id)

    queue = await _read(db, queue_id)
    assert (queue.open, queue.next_change) == (True, _at(15))
    clock.move_to(_at(15))
    assert not (await _read(db, queue_id)).open


async def test_hours_added_later_end_what_staff_set(
    db: AsyncSession, clock: time_machine.Traveller
) -> None:
    queue_id = await _add_queue(db, [])
    await queue_service(db).open(SYSTEM, queue_id)

    await schedule_service(db).create(
        SYSTEM,
        queue_id,
        Recurrence(
            rule="FREQ=DAILY;COUNT=1",
            starts_at=datetime.fromisoformat("2027-01-04T08:00:00"),
            duration=timedelta(hours=2),
        ),
    )

    clock.move_to(_at(12))
    assert (await _read(db, queue_id)).open
    clock.move_to(_at(15))
    assert not (await _read(db, queue_id)).open


async def test_the_hours_and_overrides_of_queues_are_their_own(
    db: AsyncSession, clock: time_machine.Traveller
) -> None:
    by_hours = await _add_queue(db, TWO_DAYS)
    course_id = (await db.get_one(Queue, by_hours)).course_id
    by_hand = Queue(course_id=course_id, name="Opened")
    untouched = Queue(course_id=course_id, name="Untouched")
    db.add_all([by_hand, untouched])
    await db.commit()
    await queue_service(db).open(SYSTEM, by_hand.id)
    clock.move_to(_at(14))

    queues = await queue_service(db).list_for_course(SYSTEM, course_id)

    assert {queue.id: (queue.open, queue.next_change) for queue in queues} == {
        by_hours: (True, _at(15)),
        by_hand.id: (True, None),
        untouched.id: (False, None),
    }


async def _delete_calendar(service: CalendarService, queue_id: int) -> None:
    await service.delete(SYSTEM, queue_id)


async def _sync_calendar(service: CalendarService, queue_id: int) -> None:
    await service.sync(SYSTEM, queue_id)


@pytest.mark.parametrize("end_hours", [_delete_calendar, _sync_calendar])
async def test_a_queue_opened_early_closes_when_its_calendar_drops_the_hours(
    db: AsyncSession,
    clock: time_machine.Traveller,
    calendar_feed: FakeCalendarFeed,
    end_hours: Callable[[CalendarService, int], Awaitable[None]],
) -> None:
    queue_id = await _add_queue(db, [])
    service = calendar_service(db, calendar_feed)
    calendar_feed.feeds[FEED_URL] = feed(
        event("Lab", "20270104T080000", "20270104T100000")
    )
    await service.set(SYSTEM, queue_id, FEED_URL, title_pattern("lab"))
    clock.move_to(_at(12, 50))
    await queue_service(db).open(SYSTEM, queue_id)
    clock.move_to(_at(14))
    calendar_feed.feeds[FEED_URL] = feed()

    await end_hours(service, queue_id)

    assert not (await _read(db, queue_id)).open


async def test_a_queue_closed_early_stays_closed_after_a_sync(
    db: AsyncSession,
    clock: time_machine.Traveller,
    calendar_feed: FakeCalendarFeed,
) -> None:
    queue_id = await _add_queue(db, [])
    service = calendar_service(db, calendar_feed)
    calendar_feed.feeds[FEED_URL] = feed(
        event("Lab", "20270104T080000", "20270104T100000")
    )
    await service.set(SYSTEM, queue_id, FEED_URL, title_pattern("lab"))
    clock.move_to(_at(14))
    await queue_service(db).close(SYSTEM, queue_id)

    await service.sync(SYSTEM, queue_id)

    assert not (await _read(db, queue_id)).open


async def test_a_sync_signals_the_queue_only_when_its_open_times_change(
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
    queue_changes: QueueChanges,
) -> None:
    queue_id = await _add_queue(db, [])
    service = calendar_service(db, calendar_feed)
    calendar_feed.feeds[FEED_URL] = feed(
        event("Lab", "20270104T080000", "20270104T100000")
    )

    async with queue_changes.subscribe(queue_id) as signals:
        await service.set(SYSTEM, queue_id, FEED_URL, title_pattern("lab"))
        await db.commit()
        await asyncio.wait_for(anext(signals), 2)

        await service.sync(SYSTEM, queue_id)
        await db.commit()
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(anext(signals), 0.3)

    calendar_feed.feeds[FEED_URL] = feed()
    async with queue_changes.subscribe(queue_id) as signals:
        await service.sync(SYSTEM, queue_id)
        await db.commit()
        await asyncio.wait_for(anext(signals), 2)


async def test_two_staff_members_do_not_both_open_a_queue(
    db: AsyncSession, other_db: AsyncSession
) -> None:
    queue_id = await _add_queue(db, [])
    await queue_service(db).open(SYSTEM, queue_id)
    second = asyncio.create_task(queue_service(other_db).open(SYSTEM, queue_id))
    done, _pending = await asyncio.wait({second}, timeout=0.3)
    assert not done

    await db.commit()

    with pytest.raises(ConflictError):
        await second


async def _add_queue(db: AsyncSession, hours: Hours) -> int:
    """Add a queue in a Detroit course, with open times. Return its id."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add(queue)
    await db.flush()
    db.add_all(
        TimeInterval(queue_id=queue.id, start_time=start, end_time=end)
        for start, end in hours
    )
    await db.commit()
    return queue.id


async def _read(db: AsyncSession, queue_id: int) -> QueueForStaff:
    """Return a queue as the app itself sees it now."""
    queue = await queue_service(db).get(SYSTEM, queue_id)
    assert isinstance(queue, QueueForStaff)
    return queue
