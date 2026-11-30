from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, Literal, Self, assert_never

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StringConstraints,
)

from app.core.entries import (
    EntryEventKind,
    EntryStatus,
    Outcome,
    StaffOutcome,
)
from app.core.roles import Role
from app.schemas.link import LinkPublic, Method, Paths, link, offer
from app.schemas.user import UserPublic
from app.services.entries import (
    EntriesForStaff,
    EntriesForStudent,
    Entry,
    EntryAction,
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
    """The body that closes an entry, as staff."""

    outcome: StaffOutcome
    """How the entry closed."""


class EntryLinksPublic(BaseModel):
    """The requests the reader may send about an entry now.

    There is one link for each `EntryAction`, with the action's name. It is
    null when the reader may not take the action now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    queue: LinkPublic
    read_events: LinkPublic | None
    """Read each change to the entry."""
    edit: LinkPublic | None
    """Change the description. The body is an `EntryUpdate`."""
    leave: LinkPublic | None
    """Close the entry as `left`."""
    start_help: LinkPublic | None
    stop_help: LinkPublic | None
    hand_off: LinkPublic | None
    """Pass the entry to another helper. The body is a `HandOffCreate`."""
    close: LinkPublic | None
    """Close the entry with an outcome. The body is a `ClosureCreate`."""
    pin: LinkPublic | None
    unpin: LinkPublic | None

    @classmethod
    def of(cls, entry: Entry, paths: Paths) -> Self:
        """Build the links of an entry, from what the reader may do to it."""

        def to(action: EntryAction) -> LinkPublic | None:
            return offer(
                paths,
                entry.actions,
                action,
                _entry_route(action),
                entry_id=entry.id,
            )

        return cls(
            self=link(paths, "read_entry", entry_id=entry.id),
            queue=link(paths, "read_queue", queue_id=entry.queue_id),
            read_events=to(EntryAction.read_events),
            edit=to(EntryAction.edit),
            leave=to(EntryAction.leave),
            start_help=to(EntryAction.start_help),
            stop_help=to(EntryAction.stop_help),
            hand_off=to(EntryAction.hand_off),
            close=to(EntryAction.close),
            pin=to(EntryAction.pin),
            unpin=to(EntryAction.unpin),
        )


def _entry_route(action: EntryAction) -> tuple[str, Method]:
    """Return the name and the method of the route that takes an action."""
    match action:
        case EntryAction.read_events:
            route = "list_entry_events", "GET"
        case EntryAction.edit:
            route = "edit_entry", "PATCH"
        case EntryAction.leave:
            route = "leave_entry", "POST"
        case EntryAction.start_help:
            route = "start_help", "POST"
        case EntryAction.stop_help:
            route = "stop_help", "DELETE"
        case EntryAction.hand_off:
            route = "hand_off_entry", "POST"
        case EntryAction.close:
            route = "close_entry", "POST"
        case EntryAction.pin:
            route = "pin_entry", "PUT"
        case EntryAction.unpin:
            route = "unpin_entry", "DELETE"
        case _:
            assert_never(action)
    return route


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
    links: EntryLinksPublic

    @classmethod
    def of(cls, entry: Entry, paths: Paths) -> Self:
        """Build the public form of an entry, with the reader's links."""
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
            links=EntryLinksPublic.of(entry, paths),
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


class EntryEventsLinksPublic(BaseModel):
    """The links of the changes to an entry."""

    self: LinkPublic
    entry: LinkPublic


class EntryEventsPublic(BaseModel):
    """The changes to an entry, the earliest first."""

    data: list[EntryEventPublic]
    links: EntryEventsLinksPublic

    @classmethod
    def of(
        cls, events: Iterable[EntryEvent], entry_id: int, paths: Paths
    ) -> Self:
        """Build the public form of the changes to an entry."""
        return cls(
            data=[EntryEventPublic.of(event) for event in events],
            links=EntryEventsLinksPublic(
                self=link(paths, "list_entry_events", entry_id=entry_id),
                entry=link(paths, "read_entry", entry_id=entry_id),
            ),
        )


class EntriesLinksPublic(BaseModel):
    """The links of the open entries of a queue."""

    self: LinkPublic
    queue: LinkPublic

    @classmethod
    def of(cls, queue_id: int, paths: Paths) -> Self:
        """Build the links of the open entries of a queue."""
        return cls(
            self=link(paths, "list_entries", queue_id=queue_id),
            queue=link(paths, "read_queue", queue_id=queue_id),
        )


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
    links: EntriesLinksPublic

    @classmethod
    def of(
        cls, entries: EntriesForStudent, queue_id: int, paths: Paths
    ) -> Self:
        """Build the public form of the entries a student sees."""
        own = entries.entry
        return cls(
            role=entries.role,
            waiting=entries.waiting,
            links=EntriesLinksPublic.of(queue_id, paths),
            entry=EntryPublic.of(own, paths) if own else None,
            position=entries.position,
        )


class EntriesForStaffPublic(BaseModel):
    """The open entries of a queue, as staff or an admin sees them."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    role: Literal[Role.staff, Role.admin]
    """The reader's role in the course."""
    data: list[EntryPublic]
    """Every open entry, in queue order."""
    links: EntriesLinksPublic

    @classmethod
    def of(cls, entries: EntriesForStaff, queue_id: int, paths: Paths) -> Self:
        """Build the public form of the entries staff or an admin sees."""
        return cls(
            role=entries.role,
            links=EntriesLinksPublic.of(queue_id, paths),
            data=[EntryPublic.of(entry, paths) for entry in entries.entries],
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
    def of(
        cls,
        entries: EntriesForStudent | EntriesForStaff,
        queue_id: int,
        paths: Paths,
    ) -> Self:
        """Build the public form of the entries, for the reader's role."""
        if isinstance(entries, EntriesForStudent):
            return cls(EntriesForStudentPublic.of(entries, queue_id, paths))
        return cls(EntriesForStaffPublic.of(entries, queue_id, paths))
