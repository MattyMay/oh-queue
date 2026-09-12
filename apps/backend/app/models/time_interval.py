from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DDL,
    CheckConstraint,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    event,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, relationship

if TYPE_CHECKING:
    from app.models.queue import Queue


class TimeInterval(Base, TimestampMixin):
    """An interval of time when a queue is open.

    The interval includes `start_time` and excludes `end_time`. The intervals
    of one queue do not overlap, so one can end when the next one starts. A
    cancelled interval does not count.

    An interval from a schedule has its `schedule_id` and the date of its
    occurrence. An interval from a calendar has its `calendar_id`. A one-off
    interval has none of these.
    """

    __tablename__ = "time_interval"
    __table_args__ = (
        CheckConstraint(
            "start_time < end_time", name="time_interval_start_before_end"
        ),
        ExcludeConstraint(
            ("queue_id", "="),
            (text("tstzrange(start_time, end_time)"), "&&"),
            name="time_interval_queue_id_overlap_excl",
            using="gist",
            where=text("NOT cancelled"),
        ),
        CheckConstraint(
            "schedule_id IS NULL OR occurrence_date IS NOT NULL",
            name="time_interval_occurrence_date_with_schedule",
        ),
        CheckConstraint(
            "schedule_id IS NULL OR calendar_id IS NULL",
            name="time_interval_one_source",
        ),
        UniqueConstraint(
            "schedule_id",
            "occurrence_date",
            name="time_interval_schedule_id_occurrence_date_key",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    queue_id: Mapped[int] = mapped_column(
        ForeignKey("queue.id", ondelete="CASCADE")
    )
    queue: Mapped["Queue"] = relationship(back_populates="open_intervals")
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled: Mapped[bool] = mapped_column(server_default=false())
    schedule_id: Mapped[int | None] = mapped_column(
        ForeignKey("queue_schedule.id", ondelete="SET NULL")
    )
    occurrence_date: Mapped[date | None]
    calendar_id: Mapped[int | None] = mapped_column(
        ForeignKey("queue_calendar.id", ondelete="SET NULL")
    )


event.listen(
    TimeInterval.__table__,
    "before_create",
    DDL("CREATE EXTENSION IF NOT EXISTS btree_gist"),
)
