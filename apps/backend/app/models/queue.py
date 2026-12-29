from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.entries import FieldSetting
from app.core.hours import HoursSource
from app.db.base import Base, TimestampMixin, relationship

if TYPE_CHECKING:
    from app.models.course import Course
    from app.models.queue_calendar import QueueCalendar
    from app.models.queue_schedule import QueueSchedule
    from app.models.time_interval import TimeInterval


HOURS_SOURCE = Enum(HoursSource, name="hours_source")
"""The column type of a source, shared by the tables that refer to it."""

FIELD_SETTING = Enum(FieldSetting, name="field_setting")
"""The column type of the setting of an entry field."""


class Queue(Base, TimestampMixin):
    """The place where students of one course wait in order for help.

    `hours_source` says where the queue takes its open times from. It is
    None when the queue has no row of either kind. A `QueueSchedule` or a
    `QueueCalendar` refers to the queue by its id and that source. So the
    database refuses a schedule for a queue that takes a calendar, and the
    other way round. It also refuses to change the source while rows of the
    old kind exist.

    `override_open` is what staff set by hand, open or closed, against the
    queue's hours. `override_at` is when. Both are None when staff set
    nothing. The row does not say when an override ends: that depends on the
    queue's `TimeInterval` rows.

    Each `<field>_setting` says whether the queue asks for that field of an
    entry.
    """

    __tablename__ = "queue"
    __table_args__ = (
        UniqueConstraint(
            "id", "hours_source", name="queue_id_hours_source_key"
        ),
        CheckConstraint(
            "(override_open IS NULL) = (override_at IS NULL)",
            name="queue_override_open_with_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("course.id", ondelete="CASCADE")
    )
    course: Mapped["Course"] = relationship(back_populates="queues")
    name: Mapped[str] = mapped_column(String(200))
    hours_source: Mapped[HoursSource | None] = mapped_column(HOURS_SOURCE)
    override_open: Mapped[bool | None]
    override_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    description_setting: Mapped[FieldSetting] = mapped_column(
        FIELD_SETTING,
        default=FieldSetting.required,
        server_default=FieldSetting.required.name,
    )
    location_setting: Mapped[FieldSetting] = mapped_column(
        FIELD_SETTING,
        default=FieldSetting.off,
        server_default=FieldSetting.off.name,
    )
    meeting_link_setting: Mapped[FieldSetting] = mapped_column(
        FIELD_SETTING,
        default=FieldSetting.off,
        server_default=FieldSetting.off.name,
    )
    open_intervals: Mapped[list["TimeInterval"]] = relationship(
        back_populates="queue",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    schedules: Mapped[list["QueueSchedule"]] = relationship(
        back_populates="queue",
        primaryjoin="Queue.id == foreign(QueueSchedule.queue_id)",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    calendar: Mapped["QueueCalendar | None"] = relationship(
        back_populates="queue",
        primaryjoin="Queue.id == foreign(QueueCalendar.queue_id)",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


QUEUE_NAME_KEY = Index(
    "queue_course_id_lower_name_key",
    Queue.course_id,
    func.lower(Queue.name),
    unique=True,
)
"""One queue for each name in a course, in any letter case."""
