"""Build the rows and services that many tests need.

The services share one session, wired the way `api/deps.py` wires them.
"""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.queue import Queue
from app.services.access import AccessService
from app.services.calendars import CalendarFeed, CalendarService
from app.services.courses import CourseService
from app.services.entries import EntryService
from app.services.members import MemberService
from app.services.photos import PhotoService
from app.services.queues import QueueService
from app.services.schedules import ScheduleService


def course_service(db: AsyncSession) -> CourseService:
    """Return the course service on a session."""
    return CourseService(db, AccessService(db))


def queue_service(db: AsyncSession) -> QueueService:
    """Return the queue service on a session."""
    return QueueService(db, AccessService(db), course_service(db))


def schedule_service(db: AsyncSession) -> ScheduleService:
    """Return the schedule service on a session."""
    return ScheduleService(db, AccessService(db), queue_service(db))


def calendar_service(db: AsyncSession, feed: CalendarFeed) -> CalendarService:
    """Return the calendar service on a session, reading `feed`."""
    return CalendarService(db, AccessService(db), queue_service(db), feed)


def entry_service(db: AsyncSession) -> EntryService:
    """Return the entry service on a session."""
    return EntryService(db, AccessService(db), queue_service(db))


def member_service(db: AsyncSession) -> MemberService:
    """Return the member service on a session."""
    return MemberService(
        db, AccessService(db), course_service(db), entry_service(db)
    )


def photo_service(db: AsyncSession) -> PhotoService:
    """Return the photo service on a session."""
    return PhotoService(db, AccessService(db))


def open_queue(course_id: int, name: str = "Lab") -> Queue:
    """Return the row of a queue that staff opened, and that has no hours."""
    return Queue(
        course_id=course_id,
        name=name,
        override_open=True,
        override_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
