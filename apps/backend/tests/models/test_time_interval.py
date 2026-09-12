from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hours import HoursSource
from app.models.course import Course
from app.models.queue import Queue
from app.models.queue_calendar import QueueCalendar
from app.models.queue_schedule import QueueSchedule
from app.models.time_interval import TimeInterval
from tests.ics import FEED_URL


async def test_the_database_refuses_overlapping_intervals_in_one_queue(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db, "Lab")
    db.add(TimeInterval(queue_id=queue_id, start_time=_at(9), end_time=_at(11)))
    await db.commit()
    db.add(
        TimeInterval(queue_id=queue_id, start_time=_at(10), end_time=_at(12))
    )

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_an_interval_can_start_when_another_ends(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db, "Lab")
    db.add_all(
        [
            TimeInterval(
                queue_id=queue_id, start_time=_at(9), end_time=_at(10)
            ),
            TimeInterval(
                queue_id=queue_id, start_time=_at(10), end_time=_at(11)
            ),
        ]
    )
    await db.commit()

    assert await db.scalar(select(func.count()).select_from(TimeInterval)) == 2


async def test_two_queues_can_have_overlapping_intervals(
    db: AsyncSession,
) -> None:
    lab = await _add_queue(db, "Lab")
    lecture = await _add_queue(db, "Lecture")
    db.add_all(
        [
            TimeInterval(queue_id=lab, start_time=_at(9), end_time=_at(11)),
            TimeInterval(
                queue_id=lecture, start_time=_at(10), end_time=_at(12)
            ),
        ]
    )
    await db.commit()

    assert await db.scalar(select(func.count()).select_from(TimeInterval)) == 2


@pytest.mark.parametrize(("start", "end"), [(10, 10), (11, 10)])
async def test_the_database_refuses_an_interval_unless_it_ends_after_it_starts(
    db: AsyncSession, start: int, end: int
) -> None:
    queue_id = await _add_queue(db, "Lab")
    db.add(
        TimeInterval(
            queue_id=queue_id, start_time=_at(start), end_time=_at(end)
        )
    )

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_deleting_a_queue_deletes_its_intervals(db: AsyncSession) -> None:
    deleted = await _add_queue(db, "Lab")
    kept = await _add_queue(db, "Lecture")
    db.add_all(
        [
            TimeInterval(queue_id=deleted, start_time=_at(9), end_time=_at(10)),
            TimeInterval(queue_id=kept, start_time=_at(9), end_time=_at(10)),
        ]
    )
    await db.commit()

    await db.execute(delete(Queue).where(Queue.id == deleted))
    await db.commit()

    assert await db.scalar(select(TimeInterval.queue_id)) == kept
    assert await db.scalar(select(func.count()).select_from(TimeInterval)) == 1


async def test_a_cancelled_interval_does_not_block_an_overlapping_one(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db, "Lab")
    db.add(
        TimeInterval(
            queue_id=queue_id,
            start_time=_at(9),
            end_time=_at(11),
            cancelled=True,
        )
    )
    await db.commit()
    db.add(
        TimeInterval(queue_id=queue_id, start_time=_at(10), end_time=_at(12))
    )

    await db.commit()

    assert await db.scalar(select(func.count()).select_from(TimeInterval)) == 2


async def test_the_database_refuses_two_intervals_for_one_occurrence(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db, "Lab")
    schedule_id = await _add_schedule(db, queue_id)
    day = date(2026, 10, 5)
    db.add_all(
        TimeInterval(
            queue_id=queue_id,
            schedule_id=schedule_id,
            occurrence_date=day,
            start_time=_at(hour),
            end_time=_at(hour + 1),
        )
        for hour in (9, 11)
    )

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_the_database_refuses_a_scheduled_interval_with_no_date(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db, "Lab")
    schedule_id = await _add_schedule(db, queue_id)
    db.add(
        TimeInterval(
            queue_id=queue_id,
            schedule_id=schedule_id,
            start_time=_at(9),
            end_time=_at(10),
        )
    )

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_deleting_a_schedule_keeps_its_intervals(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db, "Lab")
    schedule_id = await _add_schedule(db, queue_id)
    db.add(
        TimeInterval(
            queue_id=queue_id,
            schedule_id=schedule_id,
            occurrence_date=date(2026, 10, 5),
            start_time=_at(9),
            end_time=_at(10),
        )
    )
    await db.commit()

    await db.execute(
        delete(QueueSchedule).where(QueueSchedule.id == schedule_id)
    )
    await db.commit()

    assert (await db.execute(select(TimeInterval.schedule_id))).all() == [
        (None,)
    ]


async def test_the_database_refuses_an_interval_with_two_sources(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db, "Lab")
    schedule_id = await _add_schedule(db, queue_id)
    calendar_id = await _add_calendar(db, await _add_queue(db, "Remote"))
    db.add(
        TimeInterval(
            queue_id=queue_id,
            schedule_id=schedule_id,
            occurrence_date=date(2026, 10, 5),
            calendar_id=calendar_id,
            start_time=_at(9),
            end_time=_at(10),
        )
    )

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_deleting_a_calendar_keeps_its_intervals(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db, "Lab")
    calendar_id = await _add_calendar(db, queue_id)
    db.add(
        TimeInterval(
            queue_id=queue_id,
            calendar_id=calendar_id,
            start_time=_at(9),
            end_time=_at(10),
        )
    )
    await db.commit()

    await db.execute(
        delete(QueueCalendar).where(QueueCalendar.id == calendar_id)
    )
    await db.commit()

    assert (await db.execute(select(TimeInterval.calendar_id))).all() == [
        (None,)
    ]


async def _add_queue(db: AsyncSession, name: str) -> int:
    """Add a queue, in a course of its own, and return its id."""
    course = Course(name=f"Course for {name}", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    queue = Queue(course_id=course.id, name=name)
    db.add(queue)
    await db.flush()
    return queue.id


async def _add_schedule(db: AsyncSession, queue_id: int) -> int:
    """Add a daily schedule to a queue, and return its id."""
    await db.execute(
        update(Queue)
        .where(Queue.id == queue_id)
        .values(hours_source=HoursSource.schedules)
    )
    schedule = QueueSchedule(
        queue_id=queue_id,
        rule="FREQ=DAILY;COUNT=1",
        starts_at=datetime(2026, 10, 5, 9),  # noqa: DTZ001
        duration=timedelta(hours=1),
    )
    db.add(schedule)
    await db.flush()
    return schedule.id


async def _add_calendar(db: AsyncSession, queue_id: int) -> int:
    """Add a calendar to a queue, and return its id."""
    await db.execute(
        update(Queue)
        .where(Queue.id == queue_id)
        .values(hours_source=HoursSource.calendar)
    )
    calendar = QueueCalendar(queue_id=queue_id, url=FEED_URL, pattern="lab")
    db.add(calendar)
    await db.flush()
    return calendar.id


def _at(hour: int) -> datetime:
    """Return the given hour of one fixed day, in UTC."""
    return datetime(2026, 10, 5, hour, tzinfo=UTC)
