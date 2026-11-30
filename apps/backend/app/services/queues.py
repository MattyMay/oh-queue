import enum
from dataclasses import dataclass
from typing import Literal, assert_never

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app import models
from app.core.entries import EntryStatus
from app.core.hours import HoursSource
from app.core.roles import Role
from app.services.access import AccessService, Actor
from app.services.courses import CourseAction, CourseService
from app.services.errors import ConflictError, NotFoundError
from app.services.rules import Rule, is_admin, is_member, is_student
from app.services.system import System


class QueueAction(enum.Enum):
    """What a reader may do to a queue."""

    read_entries = "read_entries"
    watch = "watch"
    join = "join"
    read_schedules = "read_schedules"
    add_schedule = "add_schedule"
    read_calendar = "read_calendar"
    set_calendar = "set_calendar"
    sync_calendar = "sync_calendar"
    delete_calendar = "delete_calendar"
    delete = "delete"


@dataclass(frozen=True, slots=True, kw_only=True)
class Queue:
    """A queue of users to be helped in office hours.

    `actions` holds what the actor who asked for it may do to it now.
    """

    id: int
    course_id: int
    name: str
    actions: frozenset[QueueAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueForStudent:
    """A queue, as a student of its course sees it."""

    id: int
    course_id: int
    name: str
    role: Literal[Role.student]
    actions: frozenset[QueueAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueForStaff:
    """A queue, as staff or an admin of its course sees it."""

    id: int
    course_id: int
    name: str
    role: Literal[Role.staff, Role.admin]
    hours_source: HoursSource | None
    actions: frozenset[QueueAction]


class QueueService:
    """Reads, lists, creates, and deletes the queues of courses.

    It decides what an actor may do to a queue, for itself and for the
    services of what a queue holds.
    """

    def __init__(
        self, db: AsyncSession, access: AccessService, courses: CourseService
    ) -> None:
        self._db = db
        self._access = access
        self._courses = courses

    async def get(
        self, actor: Actor, queue_id: int
    ) -> QueueForStudent | QueueForStaff:
        """Return a queue, with what the actor's role may see.

        Args:
            actor: Who asks. Any member of the queue's course may read it.
            queue_id: The queue.

        Returns:
            The queue for a student, or the queue with where it takes its
            open times from for staff and admins.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not a member of the course.
        """
        row = await self._row(queue_id)
        await self._access.require_role(actor, row.course_id, Role.student)
        role = await self._access.role_in(actor, row.course_id)
        actions = (await self._actions(actor, role, [row]))[row.id]
        if role is Role.staff or role is Role.admin:
            return QueueForStaff(
                id=row.id,
                course_id=row.course_id,
                name=row.name,
                role=role,
                hours_source=row.hours_source,
                actions=actions,
            )
        return QueueForStudent(
            id=row.id,
            course_id=row.course_id,
            name=row.name,
            role=Role.student,
            actions=actions,
        )

    async def list_for_course(
        self, actor: Actor, course_id: int
    ) -> list[Queue]:
        """Return the queues of a course, by name.

        Args:
            actor: Who asks. Any member of the course may read them.
            course_id: The course.

        Returns:
            The queues, sorted by name in any letter case.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The actor is not a member of the course.
        """
        await self._courses.load(actor, course_id, CourseAction.read_queues)
        rows = list(
            await self._db.scalars(
                select(models.Queue)
                .where(models.Queue.course_id == course_id)
                .order_by(func.lower(models.Queue.name))
            )
        )
        role = await self._access.role_in(actor, course_id)
        actions = await self._actions(actor, role, rows)
        return [_to_queue(row, actions[row.id]) for row in rows]

    async def create(self, actor: Actor, course_id: int, name: str) -> Queue:
        """Add a queue to a course.

        Args:
            actor: Who asks. Only an admin of the course may add a queue.
            course_id: The course.
            name: The queue's name.

        Returns:
            The queue.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
            ConflictError: A queue in the course already has the name, in
                any letter case.
        """
        await self._courses.load(actor, course_id, CourseAction.add_queue)
        row = await self._db.scalar(
            insert(models.Queue)
            .values(course_id=course_id, name=name)
            .on_conflict_do_nothing(
                index_elements=[
                    models.Queue.course_id,
                    func.lower(models.Queue.name),
                ]
            )
            .returning(models.Queue)
        )
        if row is None:
            msg = "A queue in this course already has this name"
            raise ConflictError(msg)
        role = await self._access.role_in(actor, course_id)
        return _to_queue(row, (await self._actions(actor, role, [row]))[row.id])

    async def delete(self, actor: Actor, queue_id: int) -> None:
        """Delete a queue, with its schedules, calendar, and open times.

        Args:
            actor: Who asks. Only an admin of the queue's course may delete
                it.
            queue_id: The queue.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        row = await self.load(actor, queue_id, QueueAction.delete)
        await self._db.delete(row)
        await self._db.flush()

    async def load(
        self, actor: Actor, queue_id: int, action: QueueAction
    ) -> models.Queue:
        """Load a queue and its course, when the action's rule allows it.

        Args:
            actor: Who asks.
            queue_id: The queue.
            action: What the actor is about to do to the queue.

        Returns:
            The queue's row, with `course` loaded.

        Raises:
            NotFoundError: The queue does not exist. Or the rule refuses
                the queue's state with `NotFoundError`, such as a calendar
                that the queue does not have.
            PermissionDeniedError: The rule refuses the actor.
            ConflictError: The rule refuses the queue's state.
        """
        row = await self._row(queue_id)
        role = await self._access.role_in(actor, row.course_id)
        state = (await self._states(actor, role, [row]))[row.id]
        _rule(action).check(actor, role, state, action.value)
        return row

    async def _row(self, queue_id: int) -> models.Queue:
        """Load a queue and its course.

        Raises:
            NotFoundError: The queue does not exist.
        """
        row = await self._db.scalar(
            select(models.Queue)
            .where(models.Queue.id == queue_id)
            .options(joinedload(models.Queue.course))
        )
        if row is None:
            msg = "Queue not found"
            raise NotFoundError(msg)
        return row

    async def _actions(
        self, actor: Actor, role: Role | None, rows: list[models.Queue]
    ) -> dict[int, frozenset[QueueAction]]:
        """Return what an actor with a role may do to each queue now."""
        states = await self._states(actor, role, rows)
        return {
            row.id: frozenset(
                action
                for action in QueueAction
                if _rule(action).allows(actor, role, states[row.id])
            )
            for row in rows
        }

    async def _states(
        self, actor: Actor, role: Role | None, rows: list[models.Queue]
    ) -> dict[int, "_QueueState"]:
        """Return the state of each queue that the rules decide from."""
        joined: set[int] = set()
        if is_student(actor, role) and not isinstance(actor, System):
            joined = set(
                await self._db.scalars(
                    select(models.Entry.queue_id).where(
                        models.Entry.queue_id.in_([row.id for row in rows]),
                        models.Entry.student_id == actor.id,
                        models.Entry.status != EntryStatus.closed,
                    )
                )
            )
        return {
            row.id: _QueueState(
                hours_source=row.hours_source, joined=row.id in joined
            )
            for row in rows
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class _QueueState:
    """What the rules of a queue decide from.

    `joined` tells whether the actor has an open entry in the queue.
    """

    hours_source: HoursSource | None
    joined: bool


def _rule(action: QueueAction) -> Rule[_QueueState]:
    """Return who may take an action on a queue, and in which states."""
    match action:
        case (
            QueueAction.read_entries
            | QueueAction.watch
            | QueueAction.read_schedules
        ):
            rule = Rule[_QueueState](who=is_member)
        case QueueAction.join:
            rule = Rule[_QueueState](
                who=is_student, when=lambda state: not state.joined
            )
        case QueueAction.add_schedule:
            rule = Rule[_QueueState](
                who=is_admin,
                when=lambda state: (
                    state.hours_source is not HoursSource.calendar
                ),
            )
        case QueueAction.set_calendar:
            rule = Rule[_QueueState](
                who=is_admin,
                when=lambda state: (
                    state.hours_source is not HoursSource.schedules
                ),
            )
        case (
            QueueAction.read_calendar
            | QueueAction.sync_calendar
            | QueueAction.delete_calendar
        ):
            rule = Rule[_QueueState](
                who=is_admin,
                when=lambda state: state.hours_source is HoursSource.calendar,
                refusal=NotFoundError,
            )
        case QueueAction.delete:
            rule = Rule[_QueueState](who=is_admin)
        case _:
            assert_never(action)
    return rule


def _to_queue(row: models.Queue, actions: frozenset[QueueAction]) -> Queue:
    """Copy a queue row into a `Queue`, with what an actor may do to it."""
    return Queue(
        id=row.id, course_id=row.course_id, name=row.name, actions=actions
    )
