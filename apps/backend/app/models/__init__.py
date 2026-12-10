"""ORM models package.

Import each model module here so that Alembic autogenerate and
`Base.metadata` can discover the tables, e.g.:

    from app.models.example import Example  # noqa: F401
"""

from app.models.course import (
    COURSE_MEMBER_KEY,
    COURSE_NAME_KEY,
    Course,
    CourseMember,
)
from app.models.entry import ENTRY_ONE_OPEN_PER_STUDENT_KEY, Entry, EntryEvent
from app.models.queue import QUEUE_NAME_KEY, Queue
from app.models.queue_calendar import QueueCalendar
from app.models.queue_schedule import QueueSchedule
from app.models.time_interval import TimeInterval
from app.models.user import USER_EMAIL_KEY, User
from app.models.user_photo import UserPhoto

__all__ = [
    "COURSE_MEMBER_KEY",
    "COURSE_NAME_KEY",
    "ENTRY_ONE_OPEN_PER_STUDENT_KEY",
    "QUEUE_NAME_KEY",
    "USER_EMAIL_KEY",
    "Course",
    "CourseMember",
    "Entry",
    "EntryEvent",
    "Queue",
    "QueueCalendar",
    "QueueSchedule",
    "TimeInterval",
    "User",
    "UserPhoto",
]
