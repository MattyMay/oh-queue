from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app import models
from app.core.entries import EntryStatus, FieldSetting
from app.core.hours import HoursSource
from app.core.log_lines import LogLine
from app.core.roles import Role
from app.db.changes import announce_queue_change
from app.services.access import AccessService, Actor
from app.services.courses import CourseAction, CourseService
from app.services.duplicates import refuse_duplicate
from app.services.errors import NotFoundError
from app.services.rules import (
    Action,
    Guard,
    Permission,
    Rule,
    is_admin,
    is_member,
    is_student,
)
from app.services.system import System


@dataclass(frozen=True, slots=True, kw_only=True)
class _QueueState:
    """What the rules of a queue decide from.

    `joined` tells whether the actor has an open entry in the queue.
    """

    hours_source: HoursSource | None
    joined: bool


class QueueAction(Action):
    """What a reader may do to a queue, who may, and in which states.

    The calendar's actions fail with `NotFoundError` when the queue has no
    calendar.
    """

    read = Rule[_QueueState](who=is_member)
    join = Rule[_QueueState](who=is_student, when=lambda q: not q.joined)
    add_schedule = Rule[_QueueState](
        who=is_admin,
        when=lambda q: q.hours_source is not HoursSource.calendar,
    )
    read_calendar = Rule[_QueueState](
        who=is_admin,
        when=lambda q: q.hours_source is HoursSource.calendar,
        refusal=NotFoundError,
    )
    set_calendar = Rule[_QueueState](
        who=is_admin,
        when=lambda q: q.hours_source is not HoursSource.schedules,
    )
    sync_calendar = Rule[_QueueState](
        who=is_admin,
        when=lambda q: q.hours_source is HoursSource.calendar,
        refusal=NotFoundError,
    )
    delete_calendar = Rule[_QueueState](
        who=is_admin,
        when=lambda q: q.hours_source is HoursSource.calendar,
        refusal=NotFoundError,
    )
    edit = Rule[_QueueState](who=is_admin)
    delete = Rule[_QueueState](who=is_admin)


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldSettings:
    """Whether a queue asks for each field of an entry."""

    description: FieldSetting
    location: FieldSetting
    meeting_link: FieldSetting


@dataclass(frozen=True, slots=True, kw_only=True)
class Queue:
    """A queue of users to be helped in office hours.

    `allowed_actions` holds what the actor who asked for it may do to it now.
    """

    id: int
    course_id: int
    name: str
    fields: FieldSettings
    allowed_actions: frozenset[QueueAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueForStudent:
    """A queue, as a student of its course sees it."""

    id: int
    course_id: int
    name: str
    fields: FieldSettings
    role: Literal[Role.student]
    allowed_actions: frozenset[QueueAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueForStaff:
    """A queue, as staff or an admin of its course sees it."""

    id: int
    course_id: int
    name: str
    fields: FieldSettings
    role: Literal[Role.staff, Role.admin]
    hours_source: HoursSource | None
    allowed_actions: frozenset[QueueAction]


class QueueService:
    """Reads, lists, creates, changes, and deletes the queues of courses.

    It decides what an actor may do to a queue, for itself and for the
    services of what a queue holds.
    """

    def __init__(
        self, db: AsyncSession, access: AccessService, courses: CourseService
    ) -> None:
        self._db = db
        self._access = access
        self._courses = courses
        self._guard = Guard(access, QueueAction, self._states)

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
        queue, permission = await self._load_with_permission(
            actor, queue_id, QueueAction.read
        )
        if permission.role is Role.staff or permission.role is Role.admin:
            return QueueForStaff(
                id=queue.id,
                course_id=queue.course_id,
                name=queue.name,
                fields=_to_field_settings(queue),
                role=permission.role,
                hours_source=queue.hours_source,
                allowed_actions=permission.allowed_actions,
            )
        return QueueForStudent(
            id=queue.id,
            course_id=queue.course_id,
            name=queue.name,
            fields=_to_field_settings(queue),
            role=Role.student,
            allowed_actions=permission.allowed_actions,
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
        await self._courses.load(actor, course_id, CourseAction.read)
        queues = list(
            await self._db.scalars(
                select(models.Queue)
                .where(models.Queue.course_id == course_id)
                .order_by(func.lower(models.Queue.name))
            )
        )
        role = await self._access.role_in(actor, course_id)
        allowed_actions_per_queue = await self._guard.allowed_actions_per_row(
            actor, role, queues
        )
        return [
            _to_queue(queue, allowed_actions)
            for queue, allowed_actions in zip(
                queues, allowed_actions_per_queue, strict=True
            )
        ]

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
        queue = models.Queue(course_id=course_id, name=name)
        async with refuse_duplicate(
            self._db,
            models.QUEUE_NAME_KEY,
            "A queue in this course already has this name",
        ):
            self._db.add(queue)
        role = await self._access.role_in(actor, course_id)
        allowed_actions = await self._guard.allowed_actions(actor, role, queue)
        return _to_queue(queue, allowed_actions)

    async def edit(
        self, actor: Actor, queue_id: int, fields: FieldSettings
    ) -> Queue:
        """Change whether a queue asks for each field of an entry.

        The queue's entries do not change. The change signals the queue when
        the transaction commits.

        Args:
            actor: Who asks. Only an admin of the queue's course may change
                it.
            queue_id: The queue.
            fields: The setting of each field.

        Returns:
            The queue.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        queue, permission = await self._load_with_permission(
            actor, queue_id, QueueAction.edit
        )
        queue.description_setting = fields.description
        queue.location_setting = fields.location
        queue.meeting_link_setting = fields.meeting_link
        await self._db.flush()
        await announce_queue_change(self._db, queue_id)
        return _to_queue(queue, permission.allowed_actions)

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
        queue = await self.load(actor, queue_id, QueueAction.delete)
        await self._db.delete(queue)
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
        queue, _permission = await self._load_with_permission(
            actor, queue_id, action
        )
        return queue

    async def _load_with_permission(
        self, actor: Actor, queue_id: int, action: QueueAction
    ) -> tuple[models.Queue, Permission[QueueAction]]:
        """Load a queue and its course, when the action's rule allows it.

        Returns:
            The queue's row, with `course` loaded, and the actor's
            permission on the queue.

        Raises:
            NotFoundError: The queue does not exist. Or the rule refuses
                the queue's state with `NotFoundError`.
            PermissionDeniedError: The rule refuses the actor.
            ConflictError: The rule refuses the queue's state.
        """
        queue = await self._row(queue_id)
        permission = await self._guard.check(
            actor, queue.course_id, queue, action
        )
        return queue, permission

    async def _row(self, queue_id: int) -> models.Queue:
        """Load a queue and its course, and note its id on the log line.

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
        LogLine.current().add(queue_id=row.id)
        return row

    async def _states(
        self, actor: Actor, role: Role | None, queues: Sequence[models.Queue]
    ) -> list[_QueueState]:
        """Return the state of each queue that the rules decide from."""
        joined_queue_ids: set[int] = set()
        if is_student(actor, role) and not isinstance(actor, System):
            joined_queue_ids = set(
                await self._db.scalars(
                    select(models.Entry.queue_id).where(
                        models.Entry.queue_id.in_(
                            [queue.id for queue in queues]
                        ),
                        models.Entry.student_id == actor.id,
                        models.Entry.status != EntryStatus.closed,
                    )
                )
            )
        return [
            _QueueState(
                hours_source=queue.hours_source,
                joined=queue.id in joined_queue_ids,
            )
            for queue in queues
        ]


def _to_queue(
    row: models.Queue, allowed_actions: frozenset[QueueAction]
) -> Queue:
    """Copy a queue row into a `Queue`, with what an actor may do to it."""
    return Queue(
        id=row.id,
        course_id=row.course_id,
        name=row.name,
        fields=_to_field_settings(row),
        allowed_actions=allowed_actions,
    )


def _to_field_settings(row: models.Queue) -> FieldSettings:
    """Copy the settings of a queue row's entry fields."""
    return FieldSettings(
        description=row.description_setting,
        location=row.location_setting,
        meeting_link=row.meeting_link_setting,
    )
