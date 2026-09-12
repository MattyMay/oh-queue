from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app import models
from app.core.hours import HoursSource
from app.core.roles import Role
from app.services.access import AccessService, Actor
from app.services.errors import ConflictError, NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class Queue:
    """A queue of users to be helped in office hours."""

    id: int
    course_id: int
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueForStudent:
    """A queue, as a student of its course sees it."""

    id: int
    course_id: int
    name: str
    role: Literal[Role.student]


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueForStaff:
    """A queue, as staff or an admin of its course sees it."""

    id: int
    course_id: int
    name: str
    role: Literal[Role.staff, Role.admin]
    hours_source: HoursSource | None


class QueueService:
    """Reads, lists, creates, and deletes the queues of courses."""

    def __init__(self, db: AsyncSession, access: AccessService) -> None:
        self._db = db
        self._access = access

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
        row = await self.load(actor, queue_id, Role.student)
        role = await self._access.role_in(actor, row.course_id)
        if role is Role.staff or role is Role.admin:
            return QueueForStaff(
                id=row.id,
                course_id=row.course_id,
                name=row.name,
                role=role,
                hours_source=row.hours_source,
            )
        return QueueForStudent(
            id=row.id,
            course_id=row.course_id,
            name=row.name,
            role=Role.student,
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
        await self._access.require_role(actor, course_id, Role.student)
        rows = await self._db.scalars(
            select(models.Queue)
            .where(models.Queue.course_id == course_id)
            .order_by(func.lower(models.Queue.name))
        )
        return [_to_queue(row) for row in rows]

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
        await self._access.require_role(actor, course_id, Role.admin)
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
        return _to_queue(row)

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
        row = await self.load(actor, queue_id, Role.admin)
        await self._db.delete(row)
        await self._db.flush()

    async def load(
        self, actor: Actor, queue_id: int, minimum: Role
    ) -> models.Queue:
        """Load a queue and its course, when the actor has a role there.

        Args:
            actor: Who asks.
            queue_id: The queue.
            minimum: The lowest role the actor must have in the queue's
                course.

        Returns:
            The queue's row, with `course` loaded.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor has no role in the course, or a
                role that does not include `minimum`.
        """
        row = await self._db.scalar(
            select(models.Queue)
            .where(models.Queue.id == queue_id)
            .options(joinedload(models.Queue.course))
        )
        if row is None:
            msg = "Queue not found"
            raise NotFoundError(msg)
        await self._access.require_role(actor, row.course_id, minimum)
        return row


def _to_queue(row: models.Queue) -> Queue:
    """Copy a queue row into a `Queue`."""
    return Queue(id=row.id, course_id=row.course_id, name=row.name)
