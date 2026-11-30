"""Schedules of queues. Admins of the course manage them."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, Schedules
from app.api.responses import (
    CONFLICT,
    CREATED,
    FORBIDDEN,
    NOT_FOUND,
    UNAUTHORIZED,
)
from app.api.urls import Urls
from app.schemas.schedule import (
    ScheduleCreate,
    SchedulePublic,
    SchedulesPublic,
    ScheduleUpdate,
)

router = APIRouter(tags=["schedules"])


@router.get(
    "/queues/{queue_id}/schedules",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def list_queue_schedules(
    queue_id: int, user: CurrentUser, schedules: Schedules, urls: Urls
) -> SchedulesPublic:
    """Return the schedules of a queue to a member of its course."""
    return SchedulesPublic.of(
        await schedules.list_for_queue(user, queue_id), queue_id, urls
    )


@router.post(
    "/queues/{queue_id}/schedules",
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        **UNAUTHORIZED,
        **FORBIDDEN,
        **NOT_FOUND,
        **CONFLICT,
    },
)
async def create_queue_schedule(
    queue_id: int,
    body: ScheduleCreate,
    user: CurrentUser,
    schedules: Schedules,
    urls: Urls,
) -> SchedulePublic:
    """Add a schedule to a queue, and open the queue at each occurrence.

    Admins of the course only. It answers 409 when an occurrence overlaps
    another time the queue is open.
    """
    schedule = await schedules.create(user, queue_id, body.recurrence())
    urls.locate("read_queue_schedule", schedule_id=schedule.id)
    return SchedulePublic.of(schedule, urls)


@router.get(
    "/schedules/{schedule_id}",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def read_queue_schedule(
    schedule_id: int, user: CurrentUser, schedules: Schedules, urls: Urls
) -> SchedulePublic:
    """Return a schedule to a member of its queue's course."""
    return SchedulePublic.of(await schedules.get(user, schedule_id), urls)


@router.put(
    "/schedules/{schedule_id}",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
)
async def update_queue_schedule(
    schedule_id: int,
    body: ScheduleUpdate,
    user: CurrentUser,
    schedules: Schedules,
    urls: Urls,
) -> SchedulePublic:
    """Give a schedule a new recurrence. Admins of the course only.

    The open times that have not started follow the new recurrence. Those
    that have started, and those that are cancelled, stay. It answers 409
    when a new occurrence overlaps another time the queue is open.
    """
    return SchedulePublic.of(
        await schedules.change(user, schedule_id, body.recurrence()),
        urls,
    )


@router.delete(
    "/schedules/{schedule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def delete_queue_schedule(
    schedule_id: int, user: CurrentUser, schedules: Schedules
) -> Response:
    """Delete a schedule, and its open times that have not started.

    Admins of the course only. The open times that have started stay.
    """
    await schedules.delete(user, schedule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
