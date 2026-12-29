from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import ColumnElement, Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app import models
from app.core.entries import (
    EntryEventKind,
    EntryStatus,
    FieldSetting,
    Outcome,
    StaffOutcome,
)
from app.core.log_lines import LogLine
from app.core.roles import Role
from app.db.changes import announce_queue_change
from app.services.access import AccessService, Actor
from app.services.duplicates import refuse_duplicate
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.services.queues import QueueAction, QueueService
from app.services.rules import Action, Guard, Permission, check_action
from app.services.system import System
from app.services.users import User, to_user


def _is_student(actor: Actor, role: Role | None, row: models.Entry) -> bool:
    """Tell whether the actor is the entry's student, and in the course."""
    return role is not None and _user_id(actor) == row.student_id


def _is_staff(_actor: Actor, role: Role | None, _row: models.Entry) -> bool:
    """Tell whether the actor is staff or an admin of the entry's course."""
    return role is not None and role.includes(Role.staff)


def _is_staff_person(
    actor: Actor, role: Role | None, row: models.Entry
) -> bool:
    """Tell whether the actor is a person who is staff of the course."""
    return not isinstance(actor, System) and _is_staff(actor, role, row)


def _is_student_or_staff(
    actor: Actor, role: Role | None, row: models.Entry
) -> bool:
    """Tell whether the actor is the entry's student, or staff of the course."""
    return _is_student(actor, role, row) or _is_staff(actor, role, row)


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class _Rule:
    """Who may take an action on an entry, and in which states.

    `who` decides from the actor, their role in the course, and the entry.
    The entry must have one of `statuses`. When `pinned` is set, the entry
    must also be pinned, or not, to match.
    """

    who: Callable[[Actor, Role | None, models.Entry], bool]
    statuses: frozenset[EntryStatus]
    pinned: bool | None = None

    def allows(
        self, actor: Actor, role: Role | None, entry: models.Entry
    ) -> bool:
        """Tell whether the actor may take the action on the entry now."""
        return self.who(actor, role, entry) and self._state_allows(entry)

    def check(
        self, actor: Actor, role: Role | None, entry: models.Entry, action: str
    ) -> None:
        """Refuse an actor that the rule does not allow.

        The update that takes the action checks the entry's state, with
        `where`.

        Args:
            actor: Who asks.
            role: The actor's role in the entry's course, if any.
            entry: The entry.
            action: The action's name, for the error's message.

        Raises:
            PermissionDeniedError: `who` refuses the actor.
        """
        if not self.who(actor, role, entry):
            msg = f"You may not {action} this entry"
            raise PermissionDeniedError(msg)

    def _state_allows(self, entry: models.Entry) -> bool:
        """Tell whether the entry's state allows the action."""
        return entry.status in self.statuses and (
            self.pinned is None or entry.pinned is self.pinned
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


class EntryAction(Action):
    """What a reader may do to an entry, who may, and in which states."""

    read = _Rule(who=_is_student_or_staff, statuses=_ANY)
    edit = _Rule(who=_is_student, statuses=_WAITING)
    leave = _Rule(who=_is_student, statuses=_OPEN)
    start_help = _Rule(who=_is_staff_person, statuses=_WAITING)
    stop_help = _Rule(who=_is_staff, statuses=_HELPED)
    hand_off = _Rule(who=_is_staff, statuses=_HELPED)
    close = _Rule(who=_is_staff, statuses=_OPEN)
    pin = _Rule(who=_is_staff, statuses=_OPEN, pinned=False)
    unpin = _Rule(who=_is_staff, statuses=_OPEN, pinned=True)
    read_events = _Rule(who=_is_staff, statuses=_ANY)


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldValues:
    """What a student gives for each field of an entry.

    A field is None when the student gives no value.
    """

    description: str | None
    location: str | None
    meeting_link: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """One request for help, made by a student in one queue.

    `helper` is set only while the entry is being helped, and `outcome`
    only when it is closed. `allowed_actions` holds what the actor who asked for
    the entry may do to it now.
    """

    id: int
    queue_id: int
    student: User
    description: str | None
    location: str | None
    meeting_link: str | None
    status: EntryStatus
    helper: User | None
    outcome: Outcome | None
    pinned: bool
    priority: int
    joined_at: datetime
    allowed_actions: frozenset[EntryAction]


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

    `waiting` counts every waiting entry, and `being_helped` every entry
    being helped. `entry` is the student's own open entry, if any.
    `position` is its place among the waiting entries, from 1, and is set
    only while it waits.
    """

    role: Literal[Role.student]
    waiting: int
    being_helped: int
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
        self._guard = Guard[models.Entry, models.Entry, EntryAction](
            access, EntryAction, _states
        )

    async def join(
        self, actor: Actor, queue_id: int, values: FieldValues
    ) -> Entry:
        """Add an entry for the actor to the end of a queue.

        Args:
            actor: Who asks. Only a student of the queue's course may join.
            queue_id: The queue.
            values: The value of each field.

        Returns:
            The new entry, waiting.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not a student of the course.
            ConflictError: The queue is closed. Or the actor already has an
                open entry in it. Or the values do not fit the queue's field
                settings.
        """
        queue = await self._queues.load(actor, queue_id, QueueAction.join)
        if isinstance(actor, System):
            msg = "Only a person joins a queue"
            raise PermissionDeniedError(msg)
        entry = models.Entry(
            queue_id=queue_id,
            student_id=actor.id,
            **_asked_values(queue, values),
        )
        async with refuse_duplicate(
            self._db,
            models.ENTRY_ONE_OPEN_PER_STUDENT_KEY,
            "You already have an open entry in this queue",
        ):
            self._db.add(entry)
        self._record(entry.id, EntryEventKind.joined, actor)
        return await self._changed(actor, entry.id)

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
            entries wait and how many are being helped, and their own open
            entry with its place.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not a member of the course.
        """
        queue = await self._queues.load(actor, queue_id, QueueAction.read)
        role = await self._access.role_in(actor, queue.course_id)
        entries = list(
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
            allowed_actions_per_entry = (
                await self._guard.allowed_actions_per_row(actor, role, entries)
            )
            return EntriesForStaff(
                role=role,
                entries=[
                    _to_entry(entry, allowed_actions)
                    for entry, allowed_actions in zip(
                        entries, allowed_actions_per_entry, strict=True
                    )
                ],
            )
        waiting = [
            entry for entry in entries if entry.status is EntryStatus.waiting
        ]
        own = next(
            (entry for entry in entries if entry.student_id == _user_id(actor)),
            None,
        )
        return EntriesForStudent(
            role=Role.student,
            waiting=len(waiting),
            being_helped=sum(
                entry.status is EntryStatus.being_helped for entry in entries
            ),
            entry=(
                _to_entry(
                    own,
                    await self._guard.allowed_actions(actor, Role.student, own),
                )
                if own
                else None
            ),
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
        entry, permission = await self._load_with_permission(
            actor, entry_id, EntryAction.read
        )
        return _to_entry(entry, permission.allowed_actions)

    async def edit(
        self, actor: Actor, entry_id: int, values: FieldValues
    ) -> Entry:
        """Change the fields of a waiting entry. It keeps its place.

        A field that the queue does not ask for keeps the value it has.

        Args:
            actor: Who asks. Only the entry's student may edit it.
            entry_id: The entry.
            values: The value of each field.

        Returns:
            The entry.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The actor is not the entry's student.
            ConflictError: The entry is not waiting. Or the values do not
                fit the queue's field settings.
        """
        entry, _permission = await self._load_with_permission(
            actor, entry_id, EntryAction.edit
        )
        await self._change(
            entry, EntryAction.edit, **_asked_values(entry.queue, values)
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
        entry, _permission = await self._load_with_permission(
            actor, entry_id, EntryAction.hand_off
        )
        helper = await self._db.get(models.User, helper_id)
        helper_role = (
            await self._access.role_in(to_user(helper), entry.queue.course_id)
            if helper is not None
            else None
        )
        if helper_role is None or not helper_role.includes(Role.staff):
            msg = "No staff member of the course has this id"
            raise NotFoundError(msg)
        await self._change(entry, EntryAction.hand_off, helper_id=helper_id)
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
        entry, permission = await self._load_with_permission(
            actor, entry_id, action
        )
        if entry.status is not EntryStatus.closed and entry.pinned is pinned:
            return _to_entry(entry, permission.allowed_actions)
        await self._change(entry, action, pinned=pinned)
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
        await self._load_with_permission(
            actor, entry_id, EntryAction.read_events
        )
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

    async def close_for_students(
        self, actor: Actor, course_id: int, student_ids: Collection[int]
    ) -> None:
        """Close as `removed` each open entry of some students in a course.

        An entry that closes meanwhile, such as when its student leaves,
        stays as it is.

        Args:
            actor: Who asks. Only staff and admins of the course may.
            course_id: The course.
            student_ids: The users whose entries close.

        Raises:
            PermissionDeniedError: The actor is not staff of the course.
        """
        entries = await self._db.scalars(
            select(models.Entry)
            .join(models.Entry.queue)
            .where(
                models.Queue.course_id == course_id,
                models.Entry.student_id.in_(student_ids),
                models.Entry.status != EntryStatus.closed,
            )
        )
        role = await self._access.role_in(actor, course_id)
        entry_ids: list[int] = []
        for entry in entries:
            check_action(EntryAction.close, actor, role, entry)
            entry_ids.append(entry.id)
        closed = await self._db.execute(
            update(models.Entry)
            .where(
                models.Entry.id.in_(entry_ids),
                *EntryAction.close.value.where(),
            )
            .values(**_closed(Outcome.removed), updated_at=func.now())
            .returning(models.Entry.id, models.Entry.queue_id)
        )
        queue_ids: set[int] = set()
        for entry_id, queue_id in closed.tuples():
            self._record(
                entry_id, EntryEventKind.closed, actor, outcome=Outcome.removed
            )
            queue_ids.add(queue_id)
        await self._db.flush()
        for queue_id in sorted(queue_ids):
            await announce_queue_change(self._db, queue_id)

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
        entry, _permission = await self._load_with_permission(
            actor, entry_id, action
        )
        await self._change(entry, action, **values)

    async def _load_with_permission(
        self, actor: Actor, entry_id: int, action: EntryAction
    ) -> tuple[models.Entry, Permission[EntryAction]]:
        """Load an entry, when the action's rule allows the actor.

        The update that takes the action checks the entry's state.

        Returns:
            The entry's row, with its queue, student, and helper loaded,
            and the actor's permission on the entry.

        Raises:
            NotFoundError: The entry does not exist.
            PermissionDeniedError: The rule refuses the actor.
        """
        entry = await self._row(entry_id)
        permission = await self._guard.check(
            actor, entry.queue.course_id, entry, action
        )
        return entry, permission

    async def _row(self, entry_id: int) -> models.Entry:
        """Load an entry, with its queue, student, and helper.

        The ids of the entry and its queue go on the log line.

        Raises:
            NotFoundError: The entry does not exist.
        """
        entry = await self._db.scalar(
            _with_people(select(models.Entry))
            .where(models.Entry.id == entry_id)
            .options(joinedload(models.Entry.queue))
        )
        if entry is None:
            msg = "Entry not found"
            raise NotFoundError(msg)
        LogLine.current().add(entry_id=entry.id, queue_id=entry.queue_id)
        return entry

    async def _change(
        self, entry: models.Entry, action: EntryAction, **values: object
    ) -> None:
        """Change an entry, only while the action's rule allows its state.

        The rule is a condition of the update, so that a request that
        changed the entry first wins.

        Raises:
            ConflictError: The rule refuses the entry's state.
        """
        changed = await self._db.scalar(
            update(models.Entry)
            .where(models.Entry.id == entry.id, *action.value.where())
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
        """Add a change to an entry's history, and note it on the log line."""
        LogLine.current().add(entry_event=kind, outcome=outcome)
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
        entry = result.scalar_one()
        role = await self._access.role_in(actor, entry.queue.course_id)
        return _to_entry(
            entry, await self._guard.allowed_actions(actor, role, entry)
        )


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


def _asked_values(
    queue: models.Queue, values: FieldValues
) -> dict[str, str | None]:
    """Return the value of each field that the queue asks for, by column.

    Raises:
        ConflictError: A required field has no value, or a field that is off
            has one.
    """
    asked: dict[str, str | None] = {}
    for column, setting, value in (
        ("description", queue.description_setting, values.description),
        ("location", queue.location_setting, values.location),
        ("meeting_link", queue.meeting_link_setting, values.meeting_link),
    ):
        if setting is FieldSetting.off:
            if value is not None:
                msg = f"This queue does not ask for {column}"
                raise ConflictError(msg)
            continue
        if setting is FieldSetting.required and value is None:
            msg = f"This queue requires {column}"
            raise ConflictError(msg)
        asked[column] = value
    return asked


async def _states(
    _actor: Actor, _role: Role | None, entries: Sequence[models.Entry]
) -> Sequence[models.Entry]:
    """Return each entry as its own state: its rules decide from its row."""
    return entries


def _to_entry(
    row: models.Entry, allowed_actions: frozenset[EntryAction]
) -> Entry:
    """Copy an entry row, with its student and helper, into an `Entry`.

    Args:
        row: The entry, with its student and helper loaded.
        allowed_actions: What the actor who asked for it may do to it now.
    """
    return Entry(
        id=row.id,
        queue_id=row.queue_id,
        student=to_user(row.student),
        description=row.description,
        location=row.location,
        meeting_link=row.meeting_link,
        status=row.status,
        helper=to_user(row.helper) if row.helper is not None else None,
        outcome=row.outcome,
        pinned=row.pinned,
        priority=row.priority,
        joined_at=row.created_at,
        allowed_actions=allowed_actions,
    )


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
