from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StringConstraints,
)

from app.core.entries import EntryEventKind, EntryStatus, Outcome
from app.core.roles import Role
from app.schemas.user import UserPublic
from app.services.entries import (
    EntriesForStaff,
    EntriesForStudent,
    Entry,
    EntryEvent,
)

Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]


class EntryCreate(BaseModel):
    """The body that adds an entry to a queue."""

    description: Description
    """What the student needs help with."""


class EntryUpdate(BaseModel):
    """The body that changes a waiting entry."""

    description: Description
    """What the student needs help with."""


class HandOffCreate(BaseModel):
    """The body that passes an entry to another helper."""

    helper_id: int
    """The staff member or admin who helps from now on."""


class ClosureCreate(BaseModel):
    """The body that closes an entry."""

    outcome: Outcome
    """How the entry closed."""


class EntryPublic(BaseModel):
    """An entry, as the API returns it."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    id: int
    queue_id: int
    student: UserPublic
    description: str
    status: EntryStatus
    helper: UserPublic | None
    """Who helps, set only while the entry is being helped."""
    outcome: Outcome | None
    """How the entry closed, set only when it is closed."""
    pinned: bool
    priority: int
    joined_at: datetime

    @classmethod
    def of(cls, entry: Entry) -> Self:
        """Build the public form of an entry."""
        return cls(
            id=entry.id,
            queue_id=entry.queue_id,
            student=UserPublic.of(entry.student),
            description=entry.description,
            status=entry.status,
            helper=UserPublic.of(entry.helper) if entry.helper else None,
            outcome=entry.outcome,
            pinned=entry.pinned,
            priority=entry.priority,
            joined_at=entry.joined_at,
        )


class EntryEventPublic(BaseModel):
    """One change to an entry."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    kind: EntryEventKind
    actor: UserPublic | None
    """Who made the change, or null when the app itself made it."""
    helper: UserPublic | None
    """The new helper, when help starts or passes to another staff member."""
    outcome: Outcome | None
    """How the entry closed, set only when it closes."""
    at: datetime

    @classmethod
    def of(cls, event: EntryEvent) -> Self:
        """Build the public form of a change to an entry."""
        return cls(
            kind=event.kind,
            actor=UserPublic.of(event.actor) if event.actor else None,
            helper=UserPublic.of(event.helper) if event.helper else None,
            outcome=event.outcome,
            at=event.at,
        )


class EntryEventsPublic(BaseModel):
    """The changes to an entry, the earliest first."""

    data: list[EntryEventPublic]

    @classmethod
    def of(cls, events: Iterable[EntryEvent]) -> Self:
        """Build the public form of the changes to an entry."""
        return cls(data=[EntryEventPublic.of(event) for event in events])


class EntriesForStudentPublic(BaseModel):
    """The open entries of a queue, as a student of its course sees them."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    role: Literal[Role.student]
    """The reader's role in the course."""
    waiting: int
    """How many entries wait."""
    entry: EntryPublic | None
    """The reader's own open entry, if any."""
    position: int | None
    """The place of the reader's entry among the waiting entries, from 1.
    Null unless the entry waits."""

    @classmethod
    def of(cls, entries: EntriesForStudent) -> Self:
        """Build the public form of the entries a student sees."""
        return cls(
            role=entries.role,
            waiting=entries.waiting,
            entry=EntryPublic.of(entries.entry) if entries.entry else None,
            position=entries.position,
        )


class EntriesForStaffPublic(BaseModel):
    """The open entries of a queue, as staff or an admin sees them."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    role: Literal[Role.staff, Role.admin]
    """The reader's role in the course."""
    data: list[EntryPublic]
    """Every open entry, in queue order."""

    @classmethod
    def of(cls, entries: EntriesForStaff) -> Self:
        """Build the public form of the entries staff or an admin sees."""
        return cls(
            role=entries.role,
            data=[EntryPublic.of(entry) for entry in entries.entries],
        )


class EntriesForRolePublic(
    RootModel[
        Annotated[
            EntriesForStudentPublic | EntriesForStaffPublic,
            Field(discriminator="role"),
        ]
    ]
):
    """The open entries of a queue, as the reader's role may see them."""

    @classmethod
    def of(cls, entries: EntriesForStudent | EntriesForStaff) -> Self:
        """Build the public form of the entries, for the reader's role."""
        if isinstance(entries, EntriesForStudent):
            return cls(EntriesForStudentPublic.of(entries))
        return cls(EntriesForStaffPublic.of(entries))
