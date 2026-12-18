from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    String,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.entries import EntryEventKind, EntryStatus, Outcome
from app.db.base import Base, TimestampMixin, relationship

if TYPE_CHECKING:
    from app.models.queue import Queue
    from app.models.user import User

OUTCOME = Enum(Outcome, name="outcome")
"""The column type of an outcome, shared by the tables that refer to it."""


class Entry(Base, TimestampMixin):
    """One request for help, made by a student in one queue.

    An entry is open while it is waiting or being helped. It continues to
    exist after it closes.

    `created_at` is when the student joined. `helper_id` names the staff
    member who helps, and is set only while the entry is being helped.
    `outcome` is set only when the entry is closed. A student has at most
    one open entry in a queue.

    `description`, `location`, and `meeting_link` are the fields the student
    fills in. One is None when the student gave no value.
    """

    __tablename__ = "entry"
    __table_args__ = (
        CheckConstraint(
            "(status = 'being_helped') = (helper_id IS NOT NULL)",
            name="entry_helper_while_being_helped",
        ),
        CheckConstraint(
            "(status = 'closed') = (outcome IS NOT NULL)",
            name="entry_outcome_when_closed",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    queue_id: Mapped[int] = mapped_column(
        ForeignKey("queue.id", ondelete="CASCADE"), index=True
    )
    queue: Mapped["Queue"] = relationship()
    student_id: Mapped[int] = mapped_column(ForeignKey("user_account.id"))
    student: Mapped["User"] = relationship(foreign_keys=[student_id])
    description: Mapped[str | None] = mapped_column(String(500))
    location: Mapped[str | None] = mapped_column(String(200))
    meeting_link: Mapped[str | None] = mapped_column(String(2000))
    status: Mapped[EntryStatus] = mapped_column(
        Enum(EntryStatus, name="entry_status"),
        default=EntryStatus.waiting,
        server_default=EntryStatus.waiting.name,
    )
    helper_id: Mapped[int | None] = mapped_column(ForeignKey("user_account.id"))
    helper: Mapped["User | None"] = relationship(foreign_keys=[helper_id])
    outcome: Mapped[Outcome | None] = mapped_column(OUTCOME)
    pinned: Mapped[bool] = mapped_column(default=False, server_default=false())
    priority: Mapped[int] = mapped_column(default=0, server_default="0")


ENTRY_ONE_OPEN_PER_STUDENT_KEY = Index(
    "entry_one_open_per_student_key",
    Entry.queue_id,
    Entry.student_id,
    unique=True,
    postgresql_where=Entry.status != EntryStatus.closed,
)
"""One open entry for each student in a queue."""


class EntryEvent(Base, TimestampMixin):
    """One change to an entry: what changed, who changed it, and when.

    `created_at` is when the change happened. `actor_id` is None when the
    app itself made the change. `helper_id` names the new helper when help
    starts or passes to another staff member. `outcome` is set only when
    the entry closes.
    """

    __tablename__ = "entry_event"
    __table_args__ = (
        CheckConstraint(
            "(kind IN ('help_started', 'handed_off')) = "
            "(helper_id IS NOT NULL)",
            name="entry_event_helper_when_help_starts",
        ),
        CheckConstraint(
            "(kind = 'closed') = (outcome IS NOT NULL)",
            name="entry_event_outcome_when_closed",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("entry.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[EntryEventKind] = mapped_column(
        Enum(EntryEventKind, name="entry_event_kind")
    )
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("user_account.id"))
    actor: Mapped["User | None"] = relationship(foreign_keys=[actor_id])
    helper_id: Mapped[int | None] = mapped_column(ForeignKey("user_account.id"))
    helper: Mapped["User | None"] = relationship(foreign_keys=[helper_id])
    outcome: Mapped[Outcome | None] = mapped_column(OUTCOME)
