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
from app.services.queues import Queue, QueueForStaff, QueueForStudent

QueueName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class QueueCreate(BaseModel):
    """The body that adds a queue to a course."""

    name: QueueName


class QueuePublic(BaseModel):
    """A queue, as the API returns it."""

    id: int
    course_id: int
    name: str

    @classmethod
    def of(cls, queue: Queue) -> Self:
        """Build the public form of a queue."""
        return cls(id=queue.id, course_id=queue.course_id, name=queue.name)


class QueuesPublic(BaseModel):
    """The queues of a course."""

    data: list[QueuePublic]

    @classmethod
    def of(cls, queues: Iterable[Queue]) -> Self:
        """Build the public form of queues."""
        return cls(data=[QueuePublic.of(queue) for queue in queues])


class QueueForStudentPublic(BaseModel):
    """A queue, as a student of its course sees it."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    id: int
    course_id: int
    name: str
    role: Literal[Role.student]
    """The reader's role in the course."""

    @classmethod
    def of(cls, queue: QueueForStudent) -> Self:
        """Build the public form of a queue a student sees."""
        return cls(
            id=queue.id,
            course_id=queue.course_id,
            name=queue.name,
            role=queue.role,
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

    @classmethod
    def of(cls, queue: QueueForStaff) -> Self:
        """Build the public form of a queue that staff or an admin sees."""
        return cls(
            id=queue.id,
            course_id=queue.course_id,
            name=queue.name,
            role=queue.role,
            hours_source=queue.hours_source,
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
    def of(cls, queue: QueueForStudent | QueueForStaff) -> Self:
        """Build the public form of a queue, for the reader's role."""
        if isinstance(queue, QueueForStudent):
            return cls(QueueForStudentPublic.of(queue))
        return cls(QueueForStaffPublic.of(queue))


class QueueChangePublic(BaseModel):
    """A signal that a queue may have changed.

    Read the queue's entries again to see what changed.
    """

    queue_id: int

    @classmethod
    def of(cls, queue_id: int) -> Self:
        """Build the signal for a queue."""
        return cls(queue_id=queue_id)
