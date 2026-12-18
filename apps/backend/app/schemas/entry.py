from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    RootModel,
    StringConstraints,
    TypeAdapter,
    ValidationError,
)

from app.core.entries import (
    EntryEventKind,
    EntryStatus,
    Outcome,
    StaffOutcome,
)
from app.core.roles import Role
from app.schemas import endpoints
from app.schemas.link import AllowedActions, LinkPublic
from app.schemas.response import ResponseSchema
from app.schemas.user import UserPublic
from app.services.entries import (
    EntriesForStaff,
    EntriesForStudent,
    Entry,
    EntryAction,
    EntryEvent,
    FieldValues,
)

Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]

Location = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


_WEB_URL = TypeAdapter(HttpUrl)


def _check_web_url(url: str) -> str:
    """Refuse a URL that is not a valid http or https address.

    The URL stays as it was given. The form that `HttpUrl` returns can be
    longer, and so pass the limit on its length.
    """
    try:
        _WEB_URL.validate_python(url)
    except ValidationError as error:
        msg = "must be an http or https address"
        raise ValueError(msg) from error
    return url


MeetingLink = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=2000),
    AfterValidator(_check_web_url),
]


class EntryCreate(BaseModel):
    """The body that adds an entry to a queue.

    The queue's `fields` say which values it requires, and which it refuses.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    description: Description | None = None
    """What the student needs help with."""
    location: Location | None = None
    """Where the student is."""
    meeting_link: MeetingLink | None = None
    """The web address where staff can meet the student."""

    def values(self) -> FieldValues:
        """Return the value of each field."""
        return FieldValues(
            description=self.description,
            location=self.location,
            meeting_link=self.meeting_link,
        )


class EntryUpdate(BaseModel):
    """The body that changes a waiting entry.

    It names every field, so that a field that is left out is an error and
    does not clear its value. Null means no value. A field that the queue does
    not ask for must be null, and keeps the value it has.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    description: Description | None
    """What the student needs help with."""
    location: Location | None
    """Where the student is."""
    meeting_link: MeetingLink | None
    """The web address where staff can meet the student."""

    def values(self) -> FieldValues:
        """Return the value of each field."""
        return FieldValues(
            description=self.description,
            location=self.location,
            meeting_link=self.meeting_link,
        )


class HandOffCreate(BaseModel):
    """The body that passes an entry to another helper."""

    helper_id: int
    """The staff member or admin who helps from now on."""


class ClosureCreate(BaseModel):
    """The body that closes an entry, as staff."""

    outcome: StaffOutcome
    """How the entry closed."""


class EntryLinksPublic(ResponseSchema):
    """The requests the reader may send about an entry now.

    An action's link is null when the reader may not take it now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    queue: LinkPublic
    read_events: LinkPublic | None
    edit: LinkPublic | None
    """Change the fields. The body is an `EntryUpdate`."""
    leave: LinkPublic | None
    start_help: LinkPublic | None
    stop_help: LinkPublic | None
    hand_off: LinkPublic | None
    """Pass the entry to another helper. The body is a `HandOffCreate`."""
    close: LinkPublic | None
    """Close the entry with an outcome. The body is a `ClosureCreate`."""
    pin: LinkPublic | None
    unpin: LinkPublic | None

    @classmethod
    def of(cls, entry: Entry) -> Self:
        """Build the links of an entry, from what the reader may do to it."""
        allowed = AllowedActions(entry.allowed_actions)
        entry_id = entry.id
        return cls(
            self=endpoints.read_entry(entry_id=entry_id),
            queue=endpoints.read_queue(queue_id=entry.queue_id),
            read_events=allowed.link(
                EntryAction.read_events,
                endpoints.list_entry_events(entry_id=entry_id),
            ),
            edit=allowed.link(
                EntryAction.edit, endpoints.edit_entry(entry_id=entry_id)
            ),
            leave=allowed.link(
                EntryAction.leave, endpoints.leave_entry(entry_id=entry_id)
            ),
            start_help=allowed.link(
                EntryAction.start_help,
                endpoints.start_help(entry_id=entry_id),
            ),
            stop_help=allowed.link(
                EntryAction.stop_help,
                endpoints.stop_help(entry_id=entry_id),
            ),
            hand_off=allowed.link(
                EntryAction.hand_off,
                endpoints.hand_off_entry(entry_id=entry_id),
            ),
            close=allowed.link(
                EntryAction.close, endpoints.close_entry(entry_id=entry_id)
            ),
            pin=allowed.link(
                EntryAction.pin, endpoints.pin_entry(entry_id=entry_id)
            ),
            unpin=allowed.link(
                EntryAction.unpin, endpoints.unpin_entry(entry_id=entry_id)
            ),
        )


class EntryPublic(ResponseSchema):
    """An entry, as the API returns it."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    id: int
    queue_id: int
    student: UserPublic
    description: str | None
    """What the student needs help with."""
    location: str | None
    """Where the student is."""
    meeting_link: str | None
    """The web address where staff can meet the student."""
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
    def of(cls, entry: Entry) -> Self:
        """Build the public form of an entry, with the reader's links."""
        return cls(
            id=entry.id,
            queue_id=entry.queue_id,
            student=UserPublic.of(entry.student),
            description=entry.description,
            location=entry.location,
            meeting_link=entry.meeting_link,
            status=entry.status,
            helper=UserPublic.of(entry.helper) if entry.helper else None,
            outcome=entry.outcome,
            pinned=entry.pinned,
            priority=entry.priority,
            joined_at=entry.joined_at,
            links=EntryLinksPublic.of(entry),
        )


class EntryEventPublic(ResponseSchema):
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


class EntryEventsLinksPublic(ResponseSchema):
    """The links of the changes to an entry."""

    self: LinkPublic
    entry: LinkPublic


class EntryEventsPublic(ResponseSchema):
    """The changes to an entry, the earliest first."""

    data: list[EntryEventPublic]
    links: EntryEventsLinksPublic

    @classmethod
    def of(cls, events: Iterable[EntryEvent], entry_id: int) -> Self:
        """Build the public form of the changes to an entry."""
        return cls(
            data=[EntryEventPublic.of(event) for event in events],
            links=EntryEventsLinksPublic(
                self=endpoints.list_entry_events(entry_id=entry_id),
                entry=endpoints.read_entry(entry_id=entry_id),
            ),
        )


class EntriesLinksPublic(ResponseSchema):
    """The links of the open entries of a queue."""

    self: LinkPublic
    queue: LinkPublic

    @classmethod
    def of(cls, queue_id: int) -> Self:
        """Build the links of the open entries of a queue."""
        return cls(
            self=endpoints.list_entries(queue_id=queue_id),
            queue=endpoints.read_queue(queue_id=queue_id),
        )


class EntriesForStudentPublic(ResponseSchema):
    """The open entries of a queue, as a student of its course sees them."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    role: Literal[Role.student]
    """The reader's role in the course."""
    waiting: int
    """How many entries wait."""
    being_helped: int
    """How many entries are being helped."""
    entry: EntryPublic | None
    """The reader's own open entry, if any."""
    position: int | None
    """The place of the reader's entry among the waiting entries, from 1.
    Null unless the entry waits."""
    links: EntriesLinksPublic

    @classmethod
    def of(cls, entries: EntriesForStudent, queue_id: int) -> Self:
        """Build the public form of the entries a student sees."""
        own = entries.entry
        return cls(
            role=entries.role,
            waiting=entries.waiting,
            being_helped=entries.being_helped,
            links=EntriesLinksPublic.of(queue_id),
            entry=EntryPublic.of(own) if own else None,
            position=entries.position,
        )


class EntriesForStaffPublic(ResponseSchema):
    """The open entries of a queue, as staff or an admin sees them."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    role: Literal[Role.staff, Role.admin]
    """The reader's role in the course."""
    data: list[EntryPublic]
    """Every open entry, in queue order."""
    links: EntriesLinksPublic

    @classmethod
    def of(cls, entries: EntriesForStaff, queue_id: int) -> Self:
        """Build the public form of the entries staff or an admin sees."""
        return cls(
            role=entries.role,
            links=EntriesLinksPublic.of(queue_id),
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

    model_config = ConfigDict(strict=True)

    @classmethod
    def of(
        cls,
        entries: EntriesForStudent | EntriesForStaff,
        queue_id: int,
    ) -> Self:
        """Build the public form of the entries, for the reader's role."""
        if isinstance(entries, EntriesForStudent):
            return cls(EntriesForStudentPublic.of(entries, queue_id))
        return cls(EntriesForStaffPublic.of(entries, queue_id))
