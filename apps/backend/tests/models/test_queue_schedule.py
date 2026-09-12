from datetime import datetime, timedelta

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hours import HoursSource
from app.models.course import Course
from app.models.queue import Queue
from app.models.queue_schedule import QueueSchedule

STARTS_AT = datetime(2027, 1, 4, 15)  # noqa: DTZ001


@pytest.mark.parametrize("duration", [timedelta(0), timedelta(hours=-1)])
async def test_the_database_refuses_a_duration_that_is_not_positive(
    db: AsyncSession, duration: timedelta
) -> None:
    queue_id = await _add_queue(db, "Lab")
    db.add(
        QueueSchedule(
            queue_id=queue_id,
            rule="FREQ=DAILY;COUNT=1",
            starts_at=STARTS_AT,
            duration=duration,
        )
    )

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_deleting_a_queue_deletes_its_schedules(db: AsyncSession) -> None:
    deleted = await _add_queue(db, "Lab")
    kept = await _add_queue(db, "Remote")
    db.add_all(
        QueueSchedule(
            queue_id=queue_id,
            rule="FREQ=DAILY;COUNT=1",
            starts_at=STARTS_AT,
            duration=timedelta(hours=1),
        )
        for queue_id in (deleted, kept)
    )
    await db.commit()

    await db.execute(delete(Queue).where(Queue.id == deleted))
    await db.commit()

    assert await db.scalar(select(QueueSchedule.queue_id)) == kept
    assert await db.scalar(select(func.count()).select_from(QueueSchedule)) == 1


async def _add_queue(db: AsyncSession, name: str) -> int:
    """Add a queue, in a course of its own, and return its id."""
    course = Course(name=f"Course for {name}", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    queue = Queue(
        course_id=course.id, name=name, hours_source=HoursSource.schedules
    )
    db.add(queue)
    await db.flush()
    return queue.id
