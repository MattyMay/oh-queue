"""Queues of courses. Members read them; admins create and delete them."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, Queues
from app.api.responses import CONFLICT, FORBIDDEN, NOT_FOUND, UNAUTHORIZED
from app.schemas.queue import (
    QueueCreate,
    QueueForRolePublic,
    QueuePublic,
    QueuesPublic,
)

router = APIRouter(tags=["queues"])


@router.get(
    "/courses/{course_id}/queues",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def list_queues(
    course_id: int, user: CurrentUser, queues: Queues
) -> QueuesPublic:
    """Return the queues of a course, by name, to a member of it."""
    return QueuesPublic.of(await queues.list_for_course(user, course_id))


@router.post(
    "/courses/{course_id}/queues",
    status_code=status.HTTP_201_CREATED,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def create_queue(
    course_id: int, body: QueueCreate, user: CurrentUser, queues: Queues
) -> QueuePublic:
    """Add a queue to a course. Admins of the course only.

    It answers 409 when a queue in the course already has the name, in any
    letter case.
    """
    return QueuePublic.of(await queues.create(user, course_id, body.name))


@router.get(
    "/queues/{queue_id}", responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND}
)
async def read_queue(
    queue_id: int, user: CurrentUser, queues: Queues
) -> QueueForRolePublic:
    """Return a queue to a member of its course.

    The body depends on the reader's role. Staff and admins also see where
    the queue takes its open times from.
    """
    return QueueForRolePublic.of(await queues.get(user, queue_id))


@router.delete(
    "/queues/{queue_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def delete_queue(
    queue_id: int, user: CurrentUser, queues: Queues
) -> Response:
    """Delete a queue, with its schedules, calendar, and open times.

    Admins of the course only.
    """
    await queues.delete(user, queue_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
