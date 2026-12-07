from collections.abc import Iterable
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StringConstraints,
)

from app.core.hours import HoursSource
from app.core.roles import Role
from app.schemas import endpoints
from app.schemas.link import AllowedActions, LinkPublic
from app.schemas.response import ResponseSchema
from app.services.queues import (
    Queue,
    QueueAction,
    QueueForStaff,
    QueueForStudent,
)

QueueName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class QueueCreate(BaseModel):
    """The body that adds a queue to a course."""

    name: QueueName


class QueueLinksPublic(ResponseSchema):
    """The requests the reader may send about a queue now.

    An action's link is null when the reader may not take it now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    course: LinkPublic
    entries: LinkPublic
    changes: LinkPublic
    """Stream a signal each time the queue may have changed."""
    schedules: LinkPublic
    join: LinkPublic | None
    """Add an entry. The body is an `EntryCreate`."""
    add_schedule: LinkPublic | None
    """Add a schedule. The body is a `ScheduleCreate`."""
    read_calendar: LinkPublic | None
    set_calendar: LinkPublic | None
    """Take open times from a calendar. The body is a
    `QueueCalendarUpdate`."""
    sync_calendar: LinkPublic | None
    delete_calendar: LinkPublic | None
    delete: LinkPublic | None

    @classmethod
    def of(cls, queue: Queue | QueueForStudent | QueueForStaff) -> Self:
        """Build the links of a queue, from what the reader may do to it."""
        allowed = AllowedActions(queue.allowed_actions)
        queue_id = queue.id
        return cls(
            self=endpoints.read_queue(queue_id=queue_id),
            course=endpoints.read_course(course_id=queue.course_id),
            entries=endpoints.list_entries(queue_id=queue_id),
            changes=endpoints.watch_queue(queue_id=queue_id),
            join=allowed.link(
                QueueAction.join, endpoints.join_queue(queue_id=queue_id)
            ),
            schedules=endpoints.list_queue_schedules(queue_id=queue_id),
            add_schedule=allowed.link(
                QueueAction.add_schedule,
                endpoints.create_queue_schedule(queue_id=queue_id),
            ),
            read_calendar=allowed.link(
                QueueAction.read_calendar,
                endpoints.read_queue_calendar(queue_id=queue_id),
            ),
            set_calendar=allowed.link(
                QueueAction.set_calendar,
                endpoints.update_queue_calendar(queue_id=queue_id),
            ),
            sync_calendar=allowed.link(
                QueueAction.sync_calendar,
                endpoints.sync_queue_calendar(queue_id=queue_id),
            ),
            delete_calendar=allowed.link(
                QueueAction.delete_calendar,
                endpoints.delete_queue_calendar(queue_id=queue_id),
            ),
            delete=allowed.link(
                QueueAction.delete,
                endpoints.delete_queue(queue_id=queue_id),
            ),
        )


class QueuePublic(ResponseSchema):
    """A queue, as the API returns it."""

    id: int
    course_id: int
    name: str
    links: QueueLinksPublic

    @classmethod
    def of(cls, queue: Queue) -> Self:
        """Build the public form of a queue."""
        return cls(
            id=queue.id,
            course_id=queue.course_id,
            name=queue.name,
            links=QueueLinksPublic.of(queue),
        )


class QueuesLinksPublic(ResponseSchema):
    """The links of the queues of a course."""

    self: LinkPublic
    course: LinkPublic


class QueuesPublic(ResponseSchema):
    """The queues of a course."""

    data: list[QueuePublic]
    links: QueuesLinksPublic

    @classmethod
    def of(cls, queues: Iterable[Queue], course_id: int) -> Self:
        """Build the public form of the queues of a course."""
        return cls(
            data=[QueuePublic.of(queue) for queue in queues],
            links=QueuesLinksPublic(
                self=endpoints.list_queues(course_id=course_id),
                course=endpoints.read_course(course_id=course_id),
            ),
        )


class QueueForStudentPublic(ResponseSchema):
    """A queue, as a student of its course sees it."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    id: int
    course_id: int
    name: str
    role: Literal[Role.student]
    """The reader's role in the course."""
    links: QueueLinksPublic

    @classmethod
    def of(cls, queue: QueueForStudent) -> Self:
        """Build the public form of a queue a student sees."""
        return cls(
            id=queue.id,
            course_id=queue.course_id,
            name=queue.name,
            role=queue.role,
            links=QueueLinksPublic.of(queue),
        )


class QueueForStaffPublic(ResponseSchema):
    """A queue, as staff or an admin of its course sees it."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    id: int
    course_id: int
    name: str
    role: Literal[Role.staff, Role.admin]
    """The reader's role in the course."""
    hours_source: HoursSource | None
    """Where the queue takes its open times from, or null before it has any."""
    links: QueueLinksPublic

    @classmethod
    def of(cls, queue: QueueForStaff) -> Self:
        """Build the public form of a queue that staff or an admin sees."""
        return cls(
            id=queue.id,
            course_id=queue.course_id,
            name=queue.name,
            role=queue.role,
            hours_source=queue.hours_source,
            links=QueueLinksPublic.of(queue),
        )


class QueueForRolePublic(
    RootModel[
        Annotated[
            QueueForStudentPublic | QueueForStaffPublic,
            Field(discriminator="role"),
        ]
    ]
):
    """A queue, with what the reader's role in its course may see."""

    model_config = ConfigDict(strict=True)

    @classmethod
    def of(cls, queue: QueueForStudent | QueueForStaff) -> Self:
        """Build the public form of a queue, for the reader's role."""
        if isinstance(queue, QueueForStudent):
            return cls(QueueForStudentPublic.of(queue))
        return cls(QueueForStaffPublic.of(queue))


class QueueChangePublic(ResponseSchema):
    """A signal that a queue may have changed.

    Read the queue's entries again to see what changed.
    """

    queue_id: int

    @classmethod
    def of(cls, queue_id: int) -> Self:
        """Build the signal for a queue."""
        return cls(queue_id=queue_id)
