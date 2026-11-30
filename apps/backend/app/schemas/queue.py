from collections.abc import Iterable
from typing import Annotated, Literal, Self, assert_never

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StringConstraints,
)

from app.core.hours import HoursSource
from app.core.roles import Role
from app.schemas.link import LinkPublic, Method, Paths, link, offer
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


class QueueLinksPublic(BaseModel):
    """The requests the reader may send about a queue now.

    There is one link for each `QueueAction`, with the action's name. It is
    null when the reader may not take the action now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    course: LinkPublic
    read_entries: LinkPublic | None
    watch: LinkPublic | None
    """Stream a signal each time the queue may have changed."""
    join: LinkPublic | None
    """Add an entry. The body is an `EntryCreate`."""
    read_schedules: LinkPublic | None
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
    def of(
        cls,
        queue: Queue | QueueForStudent | QueueForStaff,
        paths: Paths,
    ) -> Self:
        """Build the links of a queue, from what the reader may do to it."""

        def to(action: QueueAction) -> LinkPublic | None:
            return offer(
                paths,
                queue.actions,
                action,
                _queue_route(action),
                queue_id=queue.id,
            )

        return cls(
            self=link(paths, "read_queue", queue_id=queue.id),
            course=link(paths, "read_course", course_id=queue.course_id),
            read_entries=to(QueueAction.read_entries),
            watch=to(QueueAction.watch),
            join=to(QueueAction.join),
            read_schedules=to(QueueAction.read_schedules),
            add_schedule=to(QueueAction.add_schedule),
            read_calendar=to(QueueAction.read_calendar),
            set_calendar=to(QueueAction.set_calendar),
            sync_calendar=to(QueueAction.sync_calendar),
            delete_calendar=to(QueueAction.delete_calendar),
            delete=to(QueueAction.delete),
        )


def _queue_route(action: QueueAction) -> tuple[str, Method]:
    """Return the name and the method of the route that takes an action."""
    match action:
        case QueueAction.read_entries:
            route = "list_entries", "GET"
        case QueueAction.watch:
            route = "watch_queue", "GET"
        case QueueAction.join:
            route = "join_queue", "POST"
        case QueueAction.read_schedules:
            route = "list_queue_schedules", "GET"
        case QueueAction.add_schedule:
            route = "create_queue_schedule", "POST"
        case QueueAction.read_calendar:
            route = "read_queue_calendar", "GET"
        case QueueAction.set_calendar:
            route = "update_queue_calendar", "PUT"
        case QueueAction.sync_calendar:
            route = "sync_queue_calendar", "POST"
        case QueueAction.delete_calendar:
            route = "delete_queue_calendar", "DELETE"
        case QueueAction.delete:
            route = "delete_queue", "DELETE"
        case _:
            assert_never(action)
    return route


class QueuePublic(BaseModel):
    """A queue, as the API returns it."""

    id: int
    course_id: int
    name: str
    links: QueueLinksPublic

    @classmethod
    def of(cls, queue: Queue, paths: Paths) -> Self:
        """Build the public form of a queue."""
        return cls(
            id=queue.id,
            course_id=queue.course_id,
            name=queue.name,
            links=QueueLinksPublic.of(queue, paths),
        )


class QueuesLinksPublic(BaseModel):
    """The links of the queues of a course."""

    self: LinkPublic
    course: LinkPublic


class QueuesPublic(BaseModel):
    """The queues of a course."""

    data: list[QueuePublic]
    links: QueuesLinksPublic

    @classmethod
    def of(cls, queues: Iterable[Queue], course_id: int, paths: Paths) -> Self:
        """Build the public form of the queues of a course."""
        return cls(
            data=[QueuePublic.of(queue, paths) for queue in queues],
            links=QueuesLinksPublic(
                self=link(paths, "list_queues", course_id=course_id),
                course=link(paths, "read_course", course_id=course_id),
            ),
        )


class QueueForStudentPublic(BaseModel):
    """A queue, as a student of its course sees it."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    id: int
    course_id: int
    name: str
    role: Literal[Role.student]
    """The reader's role in the course."""
    links: QueueLinksPublic

    @classmethod
    def of(cls, queue: QueueForStudent, paths: Paths) -> Self:
        """Build the public form of a queue a student sees."""
        return cls(
            id=queue.id,
            course_id=queue.course_id,
            name=queue.name,
            role=queue.role,
            links=QueueLinksPublic.of(queue, paths),
        )


class QueueForStaffPublic(BaseModel):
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
    def of(cls, queue: QueueForStaff, paths: Paths) -> Self:
        """Build the public form of a queue that staff or an admin sees."""
        return cls(
            id=queue.id,
            course_id=queue.course_id,
            name=queue.name,
            role=queue.role,
            hours_source=queue.hours_source,
            links=QueueLinksPublic.of(queue, paths),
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

    @classmethod
    def of(cls, queue: QueueForStudent | QueueForStaff, paths: Paths) -> Self:
        """Build the public form of a queue, for the reader's role."""
        if isinstance(queue, QueueForStudent):
            return cls(QueueForStudentPublic.of(queue, paths))
        return cls(QueueForStaffPublic.of(queue, paths))


class QueueChangePublic(BaseModel):
    """A signal that a queue may have changed.

    Read the queue's entries again to see what changed.
    """

    queue_id: int

    @classmethod
    def of(cls, queue_id: int) -> Self:
        """Build the signal for a queue."""
        return cls(queue_id=queue_id)
