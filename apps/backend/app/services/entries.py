import enum
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, assert_never

from sqlalchemy import ColumnElement, Select, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app import models
from app.core.entries import (
    EntryEventKind,
    EntryStatus,
    Outcome,
    StaffOutcome,
)
from app.core.roles import Role
from app.db.changes import announce_queue_change
from app.services.access import AccessService, Actor
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.services.queues import QueueAction, QueueService
from app.services.system import System
from app.services.users import User, to_user


class EntryAction(enum.Enum):
    """What a reader may do to an entry."""

    edit = "edit"
    leave = "leave"
    start_help = "start_help"
    stop_help = "stop_help"
    hand_off = "hand_off"
    close = "close"
    pin = "pin"
    unpin = "unpin"
    read_events = "read_events"


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """One request for help, made by a student in one queue.

    `helper` is set only while the entry is being helped, and `outcome`
    only when it is closed. `actions` holds what the actor who asked for
    the entry may do to it now.
    """

    id: int
    queue_id: int
    student: User
    description: str
    status: EntryStatus
    helper: User | None
    outcome: Outcome | None
    pinned: bool
    priority: int
    joined_at: datetime
    actions: frozenset[EntryAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryEvent:
    """One change to an entry.

    `actor` is None when the app itself made the change. `helper` is the
    new helper when help starts or passes to another staff member.
    `outcome` is set only when the entry closes.
    """

    kind: EntryEventKind
    actor: User | None
    helper: User | None
    outcome: Outcome | None
    at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class EntriesForStudent:
    """The open entries of a queue, as a student of its course sees them.

    `waiting` counts every waiting entry. `entry` is the student's own open
    entry, if any. `position` is its place among the waiting entries,
    from 1, and is set only while it waits.
    """

    role: Literal[Role.student]
    waiting: int
    entry: Entry | None
    position: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class EntriesForStaff:
    """The open entries of a queue, as staff or an admin sees them.

    `entries` holds every open entry, in queue order.
    """

    role: Literal[Role.staff, Role.admin]
    entries: list[Entry]


class EntryService:
    """Adds entries to queues, and moves them through their states.

    Each change to an entry is recorded as an `EntryEvent`, and signals the
    entry's queue when the transaction commits.
    """

    def __init__(
        self, db: AsyncSession, access: AccessService, queues: QueueService
    ) -> None:
        self._db = db
        self._access = access
        self._queues = queues

    async def join(
        self, actor: Actor, queue_id: int, description: str
    ) -> Entry:
        """Add an entry for the actor to the end of a queue.

        Args:
            actor: Who asks. Only a student of the queue's course may join.
            queue_id: The queue.
            description: What the student needs help with.

        Returns:
            The new entry, waiting.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not a student of the course.
            ConflictError: The actor already has an open entry in the queue.
        """
        await self._queues.load(actor, queue_id, QueueAction.join)
        if isinstance(actor, System):
            msg = "Only a person joins a queue"
            raise PermissionDeniedError(msg)
        entry_id = await self._db.scalar(
            insert(models.Entry)
            .values(
                queue_id=queue_id, student_id=actor.id, description=description
            )
            .on_conflict_do_nothing(
                index_elements=[models.Entry.queue_id, models.Entry.student_id],
                # A literal, not a bind parameter: in a generic plan Postgres
                # cannot match a parameter to the partial index's predicate.
                index_where=text("status != 'closed'"),
            )
            .returning(models.Entry.id)
        )
        if entry_id is None:
            msg = "You already have an open entry in this queue"
            raise ConflictError(msg)
        self._record(entry_id, EntryEventKind.joined, actor)
        return await self._changed(actor, entry_id)

    async def list_for_queue(
        self, actor: Actor, queue_id: int
    ) -> EntriesForStudent | EntriesForStaff:
        """Return a queue's open entries, with what the actor's role may see.

        The queue order is: pinned entries first, then higher
        priority, then the earlier join.

        Args:
            actor: Who asks. Any member of the queue's course may read it.
            queue_id: The queue.

        Returns:
            Every open entry for staff and admins. For a student, how many
            entries wait, and their own open entry with its place.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not a member of the course.
        """
        queue = await self._queues.load(
            actor, queue_id, QueueAction.read_entries
        )
        role = await self._access.role_in(actor, queue.course_id)
        rows = list(
            await self._db.scalars(
                _with_people(select(models.Entry))
                .where(
                    models.Entry.queue_id == queue_id,
                    models.Entry.status != EntryStatus.closed,
                )
                .order_by(*_ORDER)
            )
        )
        if role is Role.staff or role is Role.admin:
            return EntriesForStaff(
                role=role, entries=[_to_entry(r, actor, role) for r in rows]
            )
        waiting = [row for row in rows if row.status is EntryStatus.waiting]
        own = next(
            (row for row in rows if row.student_id == _user_id(actor)), None
        )
        return EntriesForStudent(
            role=Role.student,
            waiting=len(waiting),
            entry=_to_entry(own, actor, Role.student) if own else None,
            position=waiting.index(own) + 1 if own in waiting else None,
        )

    async def get(self, actor: Actor, entry_id: int) -> Entry:
        """Return an entry.

        Args:
            actor: Who asks. The entry's student, and staff and admins of the
                course, may read it.
            entry_id: The entry.

        Returns:
            The entry.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not the entry's student, and
                not staff of the course.
        """
        row, role = await self._load(actor, entry_id)
        if not (_is_student(actor, role, row) or _is_staff(actor, role, row)):
            msg = "Only the entry's student and staff may read it"
            raise PermissionDeniedError(msg)
        return await self._read(actor, entry_id)

    async def edit(
        self, actor: Actor, entry_id: int, description: str
    ) -> Entry:
        """Change the description of a waiting entry. It keeps its place.

        Args:
            actor: Who asks. Only the entry's student may edit it.
            entry_id: The entry.
            description: What the student needs help with.

        Returns:
            The entry.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not the entry's student.
            ConflictError: The entry is not waiting.
        """
        await self._act(
            actor, entry_id, EntryAction.edit, description=description
        )
        self._record(entry_id, EntryEventKind.edited, actor)
        return await self._changed(actor, entry_id)

    async def leave(self, actor: Actor, entry_id: int) -> Entry:
        """Close an open entry as `left`.

        Args:
            actor: Who asks. Only the entry's student may leave.
            entry_id: The entry.

        Returns:
            The entry, closed.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not the entry's student.
            ConflictError: The entry is already closed.
        """
        await self._act(
            actor, entry_id, EntryAction.leave, **_closed(Outcome.left)
        )
        self._record(
            entry_id, EntryEventKind.closed, actor, outcome=Outcome.left
        )
        return await self._changed(actor, entry_id)

    async def start_help(self, actor: Actor, entry_id: int) -> Entry:
        """Start to help a waiting entry. The actor becomes its helper.

        Args:
            actor: Who asks. Only staff and admins of the course may help.
            entry_id: The entry.

        Returns:
            The entry, being helped.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not staff of the course, or
                is the app itself.
            ConflictError: The entry is not waiting.
        """
        helper_id = _user_id(actor)
        await self._act(
            actor,
            entry_id,
            EntryAction.start_help,
            status=EntryStatus.being_helped,
            helper_id=helper_id,
        )
        self._record(
            entry_id, EntryEventKind.help_started, actor, helper_id=helper_id
        )
        return await self._changed(actor, entry_id)

    async def stop_help(self, actor: Actor, entry_id: int) -> Entry:
        """Put an entry that is being helped back to waiting.

        It keeps its place in the queue.

        Args:
            actor: Who asks. Only staff and admins of the course may.
            entry_id: The entry.

        Returns:
            The entry, waiting.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not staff of the course.
            ConflictError: The entry is not being helped.
        """
        await self._act(
            actor,
            entry_id,
            EntryAction.stop_help,
            status=EntryStatus.waiting,
            helper_id=None,
        )
        self._record(entry_id, EntryEventKind.help_stopped, actor)
        return await self._changed(actor, entry_id)

    async def hand_off(
        self, actor: Actor, entry_id: int, helper_id: int
    ) -> Entry:
        """Pass an entry that is being helped to another helper.

        Args:
            actor: Who asks. Only staff and admins of the course may.
            entry_id: The entry.
            helper_id: The user who helps from now on.

        Returns:
            The entry, being helped by the new helper.

        Raises:
            NotFoundError: The entry does not exist, or no staff member or
                admin of the course has the id `helper_id`.
            PermissionDeniedError: The actor is not staff of the course.
            ConflictError: The entry is not being helped.
        """
        row = await self._permit(actor, entry_id, EntryAction.hand_off)
        helper = await self._db.get(models.User, helper_id)
        role = (
            await self._access.role_in(to_user(helper), row.queue.course_id)
            if helper is not None
            else None
        )
        if role is None or not role.includes(Role.staff):
            msg = "No staff member of the course has this id"
            raise NotFoundError(msg)
        await self._change(row, EntryAction.hand_off, helper_id=helper_id)
        self._record(
            entry_id, EntryEventKind.handed_off, actor, helper_id=helper_id
        )
        return await self._changed(actor, entry_id)

    async def close(
        self, actor: Actor, entry_id: int, outcome: StaffOutcome
    ) -> Entry:
        """Close an open entry, with how it closed.

        Args:
            actor: Who asks. Only staff and admins of the course may.
            entry_id: The entry.
            outcome: How the entry closed.

        Returns:
            The entry, closed.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not staff of the course.
            ConflictError: The entry is already closed.
        """
        closed = Outcome(outcome.value)
        await self._act(actor, entry_id, EntryAction.close, **_closed(closed))
        self._record(entry_id, EntryEventKind.closed, actor, outcome=closed)
        return await self._changed(actor, entry_id)

    async def pin(self, actor: Actor, entry_id: int, *, pinned: bool) -> Entry:
        """Pin an open entry to the top of its queue, or unpin it.

        An entry that is already pinned or unpinned stays as it is.

        Args:
            actor: Who asks. Only staff and admins of the course may.
            entry_id: The entry.
            pinned: True to pin the entry, False to unpin it.

        Returns:
            The entry.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not staff of the course.
            ConflictError: The entry is closed.
        """
        action = EntryAction.pin if pinned else EntryAction.unpin
        row = await self._permit(actor, entry_id, action)
        if row.status is not EntryStatus.closed and row.pinned is pinned:
            return await self._read(actor, entry_id)
        await self._change(row, action, pinned=pinned)
        kind = EntryEventKind.pinned if pinned else EntryEventKind.unpinned
        self._record(entry_id, kind, actor)
        return await self._changed(actor, entry_id)

    async def history(self, actor: Actor, entry_id: int) -> list[EntryEvent]:
        """Return each change to an entry, the earliest first.

        Args:
            actor: Who asks. Only staff and admins of the course may read it.
            entry_id: The entry.

        Returns:
            The changes.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not staff of the course.
        """
        await self._permit(actor, entry_id, EntryAction.read_events)
        rows = await self._db.scalars(
            select(models.EntryEvent)
            .where(models.EntryEvent.entry_id == entry_id)
            .options(
                joinedload(models.EntryEvent.actor),
                joinedload(models.EntryEvent.helper),
            )
            .order_by(models.EntryEvent.id)
        )
        return [_to_event(row) for row in rows]

    async def _act(
        self,
        actor: Actor,
        entry_id: int,
        action: EntryAction,
        **values: object,
    ) -> None:
        """Change an entry, when its rule allows the actor and its state.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The rule refuses the actor.
            ConflictError: The rule refuses the entry's state.
        """
        row = await self._permit(actor, entry_id, action)
        await self._change(row, action, **values)

    async def _permit(
        self, actor: Actor, entry_id: int, action: EntryAction
    ) -> models.Entry:
        """Load an entry, when the action's rule allows the actor.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The rule refuses the actor.
        """
        row, role = await self._load(actor, entry_id)
        if not _rule(action).who(actor, role, row):
            msg = f"You may not {action.value} this entry"
            raise PermissionDeniedError(msg)
        return row

    async def _load(
        self, actor: Actor, entry_id: int
    ) -> tuple[models.Entry, Role | None]:
        """Load an entry and its queue, with the actor's role in the course.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not a member of the course.
        """
        row = await self._db.scalar(
            select(models.Entry)
            .where(models.Entry.id == entry_id)
            .options(joinedload(models.Entry.queue))
        )
        if row is None:
            msg = "Entry not found"
            raise NotFoundError(msg)
        await self._access.require_role(
            actor, row.queue.course_id, Role.student
        )
        return row, await self._access.role_in(actor, row.queue.course_id)

    async def _change(
        self, row: models.Entry, action: EntryAction, **values: object
    ) -> None:
        """Change an entry, only while the action's rule allows its state.

        The rule is a condition of the update, so that a request that
        changed the entry first wins.

        Raises:
            ConflictError: The rule refuses the entry's state.
        """
        changed = await self._db.scalar(
            update(models.Entry)
            .where(models.Entry.id == row.id, *_rule(action).where())
            .values(**values, updated_at=func.now())
            .returning(models.Entry.id)
        )
        if changed is None:
            msg = "The entry is not in a state that allows this"
            raise ConflictError(msg)

    def _record(
        self,
        entry_id: int,
        kind: EntryEventKind,
        actor: Actor,
        *,
        helper_id: int | None = None,
        outcome: Outcome | None = None,
    ) -> None:
        """Add a change to an entry's history."""
        self._db.add(
            models.EntryEvent(
                entry_id=entry_id,
                kind=kind,
                actor_id=_user_id(actor),
                helper_id=helper_id,
                outcome=outcome,
            )
        )

    async def _changed(self, actor: Actor, entry_id: int) -> Entry:
        """Signal an entry's queue, and return the entry as it is now."""
        await self._db.flush()
        entry = await self._read(actor, entry_id)
        await announce_queue_change(self._db, entry.queue_id)
        return entry

    async def _read(self, actor: Actor, entry_id: int) -> Entry:
        """Return an entry as it is in the database now, for an actor."""
        result = await self._db.execute(
            _with_people(select(models.Entry))
            .where(models.Entry.id == entry_id)
            .options(joinedload(models.Entry.queue))
            .execution_options(populate_existing=True)
        )
        row = result.scalar_one()
        role = await self._access.role_in(actor, row.queue.course_id)
        return _to_entry(row, actor, role)


_ORDER = (
    models.Entry.pinned.desc(),
    models.Entry.priority.desc(),
    models.Entry.created_at,
    models.Entry.id,
)


def _with_people(
    query: Select[tuple[models.Entry]],
) -> Select[tuple[models.Entry]]:
    """Load the student and the helper of each entry the query returns."""
    return query.options(
        joinedload(models.Entry.student), joinedload(models.Entry.helper)
    )


def _user_id(actor: Actor) -> int | None:
    """Return the actor's user id, or None for the app itself."""
    return None if isinstance(actor, System) else actor.id


def _to_entry(row: models.Entry, actor: Actor, role: Role | None) -> Entry:
    """Copy an entry row, with its student and helper, into an `Entry`.

    Args:
        row: The entry, with its student and helper loaded.
        actor: Who asked for the entry.
        role: The actor's role in the entry's course, if any.
    """
    return Entry(
        id=row.id,
        queue_id=row.queue_id,
        student=to_user(row.student),
        description=row.description,
        status=row.status,
        helper=to_user(row.helper) if row.helper is not None else None,
        outcome=row.outcome,
        pinned=row.pinned,
        priority=row.priority,
        joined_at=row.created_at,
        actions=_actions(row, actor, role),
    )


def _actions(
    row: models.Entry, actor: Actor, role: Role | None
) -> frozenset[EntryAction]:
    """Return what an actor may do to an entry in its state now."""
    return frozenset(
        action
        for action in EntryAction
        if _rule(action).who(actor, role, row) and _rule(action).allows(row)
    )


def _is_student(actor: Actor, _role: Role | None, row: models.Entry) -> bool:
    """Tell whether the actor is the entry's student."""
    return _user_id(actor) == row.student_id


def _is_staff(_actor: Actor, role: Role | None, _row: models.Entry) -> bool:
    """Tell whether the actor is staff or an admin of the entry's course."""
    return role is not None and role.includes(Role.staff)


def _is_staff_person(
    actor: Actor, role: Role | None, row: models.Entry
) -> bool:
    """Tell whether the actor is a person who is staff of the course."""
    return not isinstance(actor, System) and _is_staff(actor, role, row)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Rule:
    """Who may take an action on an entry, and in which states.

    `who` decides from the actor, their role in the course, and the entry.
    The entry must have one of `statuses`. When `pinned` is set, the entry
    must also be pinned, or not, to match.
    """

    who: Callable[[Actor, Role | None, models.Entry], bool]
    statuses: frozenset[EntryStatus]
    pinned: bool | None = None

    def allows(self, row: models.Entry) -> bool:
        """Tell whether the entry's state allows the action."""
        return row.status in self.statuses and (
            self.pinned is None or row.pinned is self.pinned
        )

    def where(self) -> list[ColumnElement[bool]]:
        """Return the conditions on an entry's row that allow the action."""
        conditions: list[ColumnElement[bool]] = [
            models.Entry.status.in_(self.statuses)
        ]
        if self.pinned is not None:
            conditions.append(models.Entry.pinned.is_(self.pinned))
        return conditions


_WAITING = frozenset({EntryStatus.waiting})
_HELPED = frozenset({EntryStatus.being_helped})
_OPEN = _WAITING | _HELPED
_ANY = frozenset(EntryStatus)


def _rule(action: EntryAction) -> _Rule:
    """Return who may take an action on an entry, and in which states."""
    match action:
        case EntryAction.edit:
            rule = _Rule(who=_is_student, statuses=_WAITING)
        case EntryAction.leave:
            rule = _Rule(who=_is_student, statuses=_OPEN)
        case EntryAction.start_help:
            rule = _Rule(who=_is_staff_person, statuses=_WAITING)
        case EntryAction.stop_help | EntryAction.hand_off:
            rule = _Rule(who=_is_staff, statuses=_HELPED)
        case EntryAction.close:
            rule = _Rule(who=_is_staff, statuses=_OPEN)
        case EntryAction.pin:
            rule = _Rule(who=_is_staff, statuses=_OPEN, pinned=False)
        case EntryAction.unpin:
            rule = _Rule(who=_is_staff, statuses=_OPEN, pinned=True)
        case EntryAction.read_events:
            rule = _Rule(who=_is_staff, statuses=_ANY)
        case _:
            assert_never(action)
    return rule


def _closed(outcome: Outcome) -> dict[str, object]:
    """Return the values that close an entry with an outcome."""
    return {
        "status": EntryStatus.closed,
        "helper_id": None,
        "pinned": False,
        "outcome": outcome,
    }


def _to_event(row: models.EntryEvent) -> EntryEvent:
    """Copy an event row, with its actor and helper, into an `EntryEvent`."""
    return EntryEvent(
        kind=row.kind,
        actor=to_user(row.actor) if row.actor is not None else None,
        helper=to_user(row.helper) if row.helper is not None else None,
        outcome=row.outcome,
        at=row.created_at,
    )
