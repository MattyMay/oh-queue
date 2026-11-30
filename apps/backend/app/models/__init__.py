"""ORM models package.

Import each model module here so that Alembic autogenerate and
`Base.metadata` can discover the tables, e.g.:

    from app.models.example import Example  # noqa: F401
"""

from app.models.course import Course, CourseMember
from app.models.entry import Entry, EntryEvent
from app.models.queue import Queue
from app.models.queue_calendar import QueueCalendar
from app.models.queue_schedule import QueueSchedule
from app.models.time_interval import TimeInterval
from app.models.user import User

__all__ = [
    "Course",
    "CourseMember",
    "Entry",
    "EntryEvent",
    "Queue",
    "QueueCalendar",
    "QueueSchedule",
    "TimeInterval",
    "User",
]
