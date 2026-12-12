"""The calendars queues take their open times from. Admins manage them."""

from fastapi import APIRouter, Response, status
from fastapi.responses import JSONResponse

from app.api.deps import Calendars, CurrentUser
from app.api.errors import error_response
from app.api.responses import (
    BAD_GATEWAY,
    CONFLICT,
    FORBIDDEN,
    NOT_FOUND,
    UNAUTHORIZED,
)
from app.core.log_lines import LogLine
from app.schemas.calendar import QueueCalendarPublic, QueueCalendarUpdate
from app.services.errors import CalendarSyncError

router = APIRouter(prefix="/queues/{queue_id}/calendar", tags=["calendars"])


@router.get("", responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND})
async def read_queue_calendar(
    queue_id: int, user: CurrentUser, calendars: Calendars
) -> QueueCalendarPublic:
    """Return the calendar of a queue. Admins of the course only."""
    return QueueCalendarPublic.of(await calendars.get(user, queue_id))


@router.put(
    "",
    responses={
        **UNAUTHORIZED,
        **FORBIDDEN,
        **NOT_FOUND,
        **CONFLICT,
        **BAD_GATEWAY,
    },
)
async def update_queue_calendar(
    queue_id: int,
    body: QueueCalendarUpdate,
    user: CurrentUser,
    calendars: Calendars,
) -> QueueCalendarPublic:
    """Take a queue's open times from a calendar. Admins of the course only.

    The queue is open while an event whose title matches the pattern is on.
    The calendar syncs at once, and then again and again. It answers 409
    when the queue has schedules. It answers 502 when the calendar cannot
    be read, or when the pattern takes too long on the event titles.
    Nothing changes then.
    """
    return QueueCalendarPublic.of(
        await calendars.set(user, queue_id, body.url, body.title_pattern())
    )


@router.post(
    "/sync",
    response_model=QueueCalendarPublic,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **BAD_GATEWAY},
)
async def sync_queue_calendar(
    queue_id: int, user: CurrentUser, calendars: Calendars
) -> QueueCalendarPublic | JSONResponse:
    """Read a queue's calendar again now. Admins of the course only.

    It answers 502 when the calendar cannot be read, or when the pattern
    takes too long on the event titles. The queue keeps its open times
    then, and the calendar shows the error.
    """
    calendar = await calendars.sync(user, queue_id)
    if calendar.sync_error is not None:
        LogLine.current().add(error=CalendarSyncError.__name__)
        # Return, not raise: an exception rolls back the error the sync kept.
        return error_response(status.HTTP_502_BAD_GATEWAY, calendar.sync_error)
    return QueueCalendarPublic.of(calendar)


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def delete_queue_calendar(
    queue_id: int, user: CurrentUser, calendars: Calendars
) -> Response:
    """Stop taking a queue's open times from its calendar. Admins only.

    The open times from the calendar that have not ended go.
    """
    await calendars.delete(user, queue_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
