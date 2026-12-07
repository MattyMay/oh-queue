from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hours import HoursSource
from app.core.log_lines import job_line
from app.db.session import transaction
from app.models.course import Course
from app.models.queue import Queue
from app.models.queue_calendar import QueueCalendar
from app.services.calendars import CalendarService
from scripts.sync_calendars import OpenCalendars, sync_once
from tests.build import calendar_service
from tests.conftest import FakeCalendarFeed
from tests.ics import FEED_URL, feed
from tests.logs import capture_lines, only_line

OTHER_URL = FEED_URL.replace("private-y", "private-z")


async def test_a_sync_that_works_exits_with_0(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    await _add_calendar(db, "Lab", FEED_URL)
    calendar_feed.feeds[FEED_URL] = feed()

    code = await sync_once(_open_calendars(db, calendar_feed))

    assert code == 0


async def test_a_sync_that_fails_exits_with_1(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    await _add_calendar(db, "Lab", FEED_URL)

    code = await sync_once(_open_calendars(db, calendar_feed))

    assert code == 1


async def test_a_sync_notes_its_counts_and_the_queues_that_failed(
    db: AsyncSession,
    calendar_feed: FakeCalendarFeed,
    caplog: pytest.LogCaptureFixture,
) -> None:
    capture_lines(caplog)
    broken_id = await _add_calendar(db, "Lab", FEED_URL)
    await _add_calendar(db, "Remote", OTHER_URL)
    calendar_feed.feeds[OTHER_URL] = feed()

    with job_line("sync_calendars", "dev"):
        await sync_once(_open_calendars(db, calendar_feed))

    written = only_line(caplog)
    assert written == written | {
        "calendars": 2,
        "calendars_failed": 1,
        "failed_queue_ids": [broken_id],
    }


async def test_a_sync_goes_on_past_a_calendar_that_fails(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    broken_id = await _add_calendar(db, "Lab", FEED_URL)
    working_id = await _add_calendar(db, "Remote", OTHER_URL)
    calendar_feed.feeds[OTHER_URL] = feed()

    await sync_once(_open_calendars(db, calendar_feed))

    rows = await db.execute(
        select(
            QueueCalendar.queue_id,
            QueueCalendar.synced_at.is_not(None),
            QueueCalendar.sync_error.is_not(None),
        ).order_by(QueueCalendar.queue_id)
    )
    assert list(rows.tuples()) == [
        (broken_id, False, True),
        (working_id, True, False),
    ]


async def test_a_sync_leaves_out_a_queue_deleted_while_it_runs(
    db: AsyncSession, calendar_feed: FakeCalendarFeed
) -> None:
    deleted_id = await _add_calendar(db, "Lab", FEED_URL)
    await _add_calendar(db, "Remote", OTHER_URL)
    calendar_feed.feeds[OTHER_URL] = feed()

    async def delete_the_first_queue() -> None:
        await db.execute(delete(Queue).where(Queue.id == deleted_id))

    code = await sync_once(
        _open_calendars(db, calendar_feed, after_list=delete_the_first_queue)
    )

    assert code == 0


def _open_calendars(
    db: AsyncSession,
    feed: FakeCalendarFeed,
    after_list: Callable[[], Awaitable[None]] | None = None,
) -> OpenCalendars:
    """Open transactions on the test database, with the fake feeds.

    Args:
        db: The test session.
        feed: The feeds the service reads.
        after_list: Runs in the transaction that follows the list of
            calendars, before the first calendar syncs.
    """
    opened = 0

    @asynccontextmanager
    async def open_calendars() -> AsyncGenerator[CalendarService]:
        nonlocal opened
        opened += 1
        async with transaction(db):
            if opened == 2 and after_list is not None:
                await after_list()
            yield calendar_service(db, feed)

    return open_calendars


async def _add_calendar(db: AsyncSession, name: str, url: str) -> int:
    """Add a queue with a calendar at a URL. Return the queue's id."""
    course = await db.scalar(select(Course))
    if course is None:
        course = Course(name="EECS 280", timezone="America/Detroit")
        db.add(course)
        await db.flush()
    queue = Queue(
        course_id=course.id, name=name, hours_source=HoursSource.calendar
    )
    db.add(queue)
    await db.flush()
    db.add(QueueCalendar(queue_id=queue.id, url=url, pattern="lab"))
    await db.commit()
    return queue.id
