"""Queues of courses. Members read them, and staff open and close them.

Admins change them.
"""

from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from fastapi.sse import EventSourceResponse

from app.api.deps import Changes, CurrentUser, Queues
from app.api.responses import (
    CONFLICT,
    CREATED,
    FORBIDDEN,
    NOT_FOUND,
    UNAUTHORIZED,
)
from app.schemas import endpoints
from app.schemas.queue import (
    QueueChangePublic,
    QueueCreate,
    QueueForRolePublic,
    QueuePublic,
    QueuesPublic,
    QueueUpdate,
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
    return QueuesPublic.of(
        await queues.list_for_course(user, course_id), course_id
    )


@router.post(
    "/courses/{course_id}/queues",
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        **UNAUTHORIZED,
        **FORBIDDEN,
        **NOT_FOUND,
        **CONFLICT,
    },
)
async def create_queue(
    course_id: int,
    body: QueueCreate,
    user: CurrentUser,
    queues: Queues,
    response: Response,
) -> QueuePublic:
    """Add a queue to a course. Admins of the course only.

    It answers 409 when a queue in the course already has the name, in any
    letter case.
    """
    queue = await queues.create(user, course_id, body.name)
    response.headers["Location"] = endpoints.read_queue(queue_id=queue.id).href
    return QueuePublic.of(queue)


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


@router.patch(
    "/queues/{queue_id}",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def edit_queue(
    queue_id: int, body: QueueUpdate, user: CurrentUser, queues: Queues
) -> QueuePublic:
    """Change which fields of an entry a queue asks for.

    Admins of the course only. The entries in the queue do not change.
    """
    return QueuePublic.of(
        await queues.edit(user, queue_id, body.fields.settings())
    )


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


@router.post(
    "/queues/{queue_id}/open",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def open_queue(
    queue_id: int, user: CurrentUser, queues: Queues
) -> QueuePublic:
    """Open a queue by hand, until its hours next close it.

    Staff and admins of the course only. A queue with no hours ahead stays
    open until someone closes it. It answers 409 when the queue is open.
    """
    return QueuePublic.of(await queues.open(user, queue_id))


@router.post(
    "/queues/{queue_id}/close",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def close_queue(
    queue_id: int, user: CurrentUser, queues: Queues
) -> QueuePublic:
    """Close a queue by hand, until its hours next open it.

    Staff and admins of the course only. The entries in the queue stay open.
    It answers 409 when the queue is closed.
    """
    return QueuePublic.of(await queues.close(user, queue_id))


async def _readable_queue(
    queue_id: int, user: CurrentUser, queues: Queues
) -> int:
    """Return the id of a queue the reader may read.

    The check runs before the stream starts, so that a refusal can still
    answer with its status. The request's session closes before the
    stream starts.
    """
    await queues.get(user, queue_id)
    return queue_id


@router.get(
    "/queues/{queue_id}/changes",
    response_class=EventSourceResponse,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def watch_queue(
    queue_id: Annotated[int, Depends(_readable_queue)], changes: Changes
) -> AsyncIterable[QueueChangePublic]:
    """Stream a signal each time a queue may have changed.

    The stream sends one signal when it opens, and then one after each
    change. Read the queue and its entries again on each signal. Signals that
    come close together may arrive as one.
    """
    async with changes.subscribe(queue_id) as signals:
        yield QueueChangePublic.of(queue_id)
        async for _ in signals:
            yield QueueChangePublic.of(queue_id)
