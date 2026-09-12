from datetime import datetime, timedelta

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hours import HoursSource
from app.models.course import Course
from app.models.queue import Queue
from app.models.queue_calendar import QueueCalendar
from app.models.queue_schedule import QueueSchedule
from tests.ics import FEED_URL


async def test_the_database_refuses_a_name_in_another_case_in_one_course(
    db: AsyncSession,
) -> None:
    course = Course(name="EECS 280", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    db.add(Queue(course_id=course.id, name="Lab"))
    await db.commit()
    db.add(Queue(course_id=course.id, name="lab"))

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_two_courses_can_have_queues_with_the_same_name(
    db: AsyncSession,
) -> None:
    first = Course(name="EECS 280", timezone="America/Detroit")
    second = Course(name="EECS 281", timezone="America/Detroit")
    db.add_all([first, second])
    await db.flush()
    db.add_all(
        [
            Queue(course_id=first.id, name="Lab"),
            Queue(course_id=second.id, name="Lab"),
        ]
    )
    await db.commit()

    assert await db.scalar(select(func.count()).select_from(Queue)) == 2


async def test_deleting_a_course_deletes_its_queues(db: AsyncSession) -> None:
    deleted = Course(name="EECS 280", timezone="America/Detroit")
    kept = Course(name="EECS 281", timezone="America/Detroit")
    db.add_all([deleted, kept])
    await db.flush()
    db.add_all(
        [
            Queue(course_id=deleted.id, name="Lab"),
            Queue(course_id=kept.id, name="Lab"),
        ]
    )
    await db.commit()

    await db.execute(delete(Course).where(Course.id == deleted.id))
    await db.commit()

    assert await db.scalar(select(Queue.course_id)) == kept.id
    assert await db.scalar(select(func.count()).select_from(Queue)) == 1


@pytest.mark.parametrize("source", [None, HoursSource.calendar])
async def test_the_database_refuses_a_schedule_unless_the_queue_takes_them(
    db: AsyncSession, source: HoursSource | None
) -> None:
    queue_id = await _add_sourced_queue(db, source)
    db.add(_schedule(queue_id))

    with pytest.raises(IntegrityError):
        await db.commit()


@pytest.mark.parametrize("source", [None, HoursSource.schedules])
async def test_the_database_refuses_a_calendar_unless_the_queue_takes_one(
    db: AsyncSession, source: HoursSource | None
) -> None:
    queue_id = await _add_sourced_queue(db, source)
    db.add(_calendar(queue_id))

    with pytest.raises(IntegrityError):
        await db.commit()


@pytest.mark.parametrize("change", [None, HoursSource.calendar])
async def test_a_queue_with_schedules_keeps_its_source(
    db: AsyncSession, change: HoursSource | None
) -> None:
    queue_id = await _add_sourced_queue(db, HoursSource.schedules)
    db.add(_schedule(queue_id))
    await db.commit()

    with pytest.raises(IntegrityError):
        await _set_source(db, queue_id, change)


@pytest.mark.parametrize("change", [None, HoursSource.schedules])
async def test_a_queue_with_a_calendar_keeps_its_source(
    db: AsyncSession, change: HoursSource | None
) -> None:
    queue_id = await _add_sourced_queue(db, HoursSource.calendar)
    db.add(_calendar(queue_id))
    await db.commit()

    with pytest.raises(IntegrityError):
        await _set_source(db, queue_id, change)


async def test_a_schedule_cannot_claim_to_be_a_calendar(
    db: AsyncSession,
) -> None:
    queue_id = await _add_sourced_queue(db, HoursSource.calendar)
    schedule = _schedule(queue_id)
    schedule.source = HoursSource.calendar
    db.add(schedule)

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_a_calendar_cannot_claim_to_be_a_schedule(
    db: AsyncSession,
) -> None:
    queue_id = await _add_sourced_queue(db, HoursSource.schedules)
    calendar = _calendar(queue_id)
    calendar.source = HoursSource.schedules
    db.add(calendar)

    with pytest.raises(IntegrityError):
        await db.commit()


async def _add_sourced_queue(
    db: AsyncSession, source: HoursSource | None
) -> int:
    """Add a queue that takes its open times from a source. Return its id."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab", hours_source=source)
    db.add(queue)
    await db.commit()
    return queue.id


async def _set_source(
    db: AsyncSession, queue_id: int, source: HoursSource | None
) -> None:
    """Change where a queue takes its open times from, and commit."""
    await db.execute(
        update(Queue).where(Queue.id == queue_id).values(hours_source=source)
    )
    await db.commit()


def _schedule(queue_id: int) -> QueueSchedule:
    """Return a daily schedule for a queue."""
    return QueueSchedule(
        queue_id=queue_id,
        rule="FREQ=DAILY;COUNT=1",
        starts_at=datetime(2027, 1, 4, 15),  # noqa: DTZ001
        duration=timedelta(hours=1),
    )


def _calendar(queue_id: int) -> QueueCalendar:
    """Return a calendar for a queue."""
    return QueueCalendar(queue_id=queue_id, url=FEED_URL, pattern="lab")
