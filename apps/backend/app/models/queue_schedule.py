from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.hours import HoursSource
from app.db.base import Base, TimestampMixin, relationship
from app.models.queue import HOURS_SOURCE

if TYPE_CHECKING:
    from app.models.queue import Queue


class QueueSchedule(Base, TimestampMixin):
    """A time when a queue opens again and again.

    `starts_at` is wall time in the course's time zone. Each occurrence of
    the rule becomes a `TimeInterval`.
    """

    __tablename__ = "queue_schedule"
    __table_args__ = (
        CheckConstraint(
            "duration > interval '0'", name="queue_schedule_duration_positive"
        ),
        CheckConstraint(
            "source = 'schedules'", name="queue_schedule_source_schedules"
        ),
        ForeignKeyConstraint(
            ["queue_id", "source"],
            ["queue.id", "queue.hours_source"],
            ondelete="CASCADE",
            name="queue_schedule_queue_id_source_fkey",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    queue_id: Mapped[int]
    source: Mapped[HoursSource] = mapped_column(
        HOURS_SOURCE,
        default=HoursSource.schedules,
        server_default=HoursSource.schedules.name,
    )
    queue: Mapped["Queue"] = relationship(
        back_populates="schedules",
        primaryjoin="Queue.id == foreign(QueueSchedule.queue_id)",
    )
    rule: Mapped[str] = mapped_column(Text())
    starts_at: Mapped[datetime] = mapped_column(DateTime())
    duration: Mapped[timedelta]
