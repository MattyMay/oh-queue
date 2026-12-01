from datetime import datetime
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


class QueueCalendar(Base, TimestampMixin):
    """A calendar feed that a queue takes its open times from.

    The events whose titles match `pattern` are the times the queue is
    open. `url` is a secret: it can read the whole calendar. The app does
    not return it from the API, or put it in an error message or a log.
    """

    __tablename__ = "queue_calendar"
    __table_args__ = (
        CheckConstraint(
            "source = 'calendar'", name="queue_calendar_source_calendar"
        ),
        ForeignKeyConstraint(
            ["queue_id", "source"],
            ["queue.id", "queue.hours_source"],
            ondelete="CASCADE",
            name="queue_calendar_queue_id_source_fkey",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    queue_id: Mapped[int] = mapped_column(unique=True)
    source: Mapped[HoursSource] = mapped_column(
        HOURS_SOURCE,
        default=HoursSource.calendar,
        server_default=HoursSource.calendar.name,
    )
    queue: Mapped["Queue"] = relationship(
        back_populates="calendar",
        primaryjoin="Queue.id == foreign(QueueCalendar.queue_id)",
    )
    url: Mapped[str] = mapped_column(Text())
    pattern: Mapped[str] = mapped_column(Text())
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sync_error: Mapped[str | None] = mapped_column(Text())
