import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hours import HoursSource
from app.models.course import Course
from app.models.queue import Queue
from app.models.queue_calendar import QueueCalendar
from tests.ics import FEED_URL


async def test_the_database_refuses_a_second_calendar_for_a_queue(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db, "Lab")
    db.add(QueueCalendar(queue_id=queue_id, url=FEED_URL, pattern="lab"))
    await db.commit()
    db.add(QueueCalendar(queue_id=queue_id, url=FEED_URL, pattern="remote"))

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_deleting_a_queue_deletes_its_calendar(db: AsyncSession) -> None:
    deleted = await _add_queue(db, "Lab")
    kept = await _add_queue(db, "Remote")
    db.add_all(
        QueueCalendar(queue_id=queue_id, url=FEED_URL, pattern="office")
        for queue_id in (deleted, kept)
    )
    await db.commit()

    await db.execute(delete(Queue).where(Queue.id == deleted))
    await db.commit()

    assert await db.scalar(select(QueueCalendar.queue_id)) == kept
    assert await db.scalar(select(func.count()).select_from(QueueCalendar)) == 1


async def _add_queue(db: AsyncSession, name: str) -> int:
    """Add a queue, in a course of its own, and return its id."""
    course = Course(name=f"Course for {name}", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    queue = Queue(
        course_id=course.id, name=name, hours_source=HoursSource.calendar
    )
    db.add(queue)
    await db.flush()
    return queue.id
