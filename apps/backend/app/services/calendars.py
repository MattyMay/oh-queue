import asyncio
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Protocol
from zoneinfo import ZoneInfo

import httpx2
import regex
from sqlalchemy import delete, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.hours import HoursSource
from app.core.ical import CalendarEvent, events_between, title_pattern
from app.db.changes import announce_queue_change
from app.services.access import AccessService, Actor
from app.services.errors import (
    CalendarSyncError,
    NotFoundError,
)
from app.services.openings import drop_ended_override
from app.services.queues import QueueAction, QueueService

SYNC_AHEAD = timedelta(weeks=8)
"""How far ahead a sync reads a calendar."""

MAX_FEED_BYTES = 20_000_000
"""The largest calendar feed a sync reads."""

PATTERN_SECONDS = 0.5
"""How long a sync may spend to match its pattern on every event title."""

type Times = list[tuple[datetime, datetime]]


class CalendarFeed(Protocol):
    """Reads calendar feeds."""

    async def fetch(self, url: str) -> bytes:
        """Return the iCalendar text at a URL.

        Raises:
            CalendarSyncError: The feed could not be read.
        """
        ...


class HttpCalendarFeed:
    """Reads calendar feeds over HTTPS."""

    async def fetch(self, url: str) -> bytes:
        """Return the iCalendar text at a URL.

        The error messages leave out the URL, because it is a secret.

        Raises:
            CalendarSyncError: The feed could not be read.
        """
        async with httpx2.AsyncClient(timeout=30) as client:
            try:
                response = await client.get(url)
            except httpx2.HTTPError as error:
                msg = "The calendar could not be reached"
                raise CalendarSyncError(msg) from error
        if response.status_code != HTTPStatus.OK:
            msg = f"The calendar answered with status {response.status_code}"
            raise CalendarSyncError(msg)
        if len(response.content) > MAX_FEED_BYTES:
            msg = "The calendar is too large to read"
            raise CalendarSyncError(msg)
        return response.content


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueCalendar:
    """The calendar a queue takes its open times from.

    It leaves out the feed's URL, because the URL is a secret.
    """

    queue_id: int
    pattern: str
    synced_at: datetime | None
    sync_error: str | None


class CalendarService:
    """Takes the open times of queues from calendar feeds.

    A sync reads the events whose titles match the queue's pattern, from
    now to `SYNC_AHEAD`. A recurring event gives each of its occurrences.
    Events that overlap or touch become one open time. The sync replaces the
    open times it made before that have not ended. A change to the open times
    signals the queue when the transaction commits.
    """

    def __init__(
        self,
        db: AsyncSession,
        access: AccessService,
        queues: QueueService,
        feed: CalendarFeed,
    ) -> None:
        self._db = db
        self._access = access
        self._queues = queues
        self._feed = feed

    async def get(self, actor: Actor, queue_id: int) -> QueueCalendar:
        """Return the calendar of a queue.

        Args:
            actor: Who asks. Only an admin of the queue's course may read it.
            queue_id: The queue.

        Returns:
            The calendar.

        Raises:
            NotFoundError: The queue does not exist, or has no calendar.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        queue = await self._queues.load(
            actor, queue_id, QueueAction.read_calendar
        )
        return _to_calendar(await self._row(queue.id))

    async def set(
        self,
        actor: Actor,
        queue_id: int,
        url: str,
        pattern: regex.Pattern[str],
    ) -> QueueCalendar:
        """Take a queue's open times from a calendar, and sync it.

        Nothing changes when the calendar cannot be read.

        Args:
            actor: Who asks. Only an admin of the queue's course may set it.
            queue_id: The queue.
            url: The calendar's iCalendar feed.
            pattern: Finds the titles of the events when the queue is open.
                Make it with `title_pattern`.

        Returns:
            The calendar.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
            ConflictError: The queue takes its open times from schedules.
            CalendarSyncError: The calendar could not be read.
        """
        queue = await self._queues.load(
            actor, queue_id, QueueAction.set_calendar
        )
        now = datetime.now(UTC)
        times = await self._open_times(url, pattern, queue, now)
        row = await self._db.scalar(
            select(models.QueueCalendar).where(
                models.QueueCalendar.queue_id == queue.id
            )
        )
        if row is None:
            queue.hours_source = HoursSource.calendar
            await self._db.flush()
            row = models.QueueCalendar(queue_id=queue.id)
            self._db.add(row)
        row.url = url
        row.pattern = pattern.pattern
        await self._db.flush()
        await self._replace_open_times(queue, row, times, now)
        await self._db.flush()
        return _to_calendar(row)

    async def sync(self, actor: Actor, queue_id: int) -> QueueCalendar:
        """Read a queue's calendar again.

        When the calendar cannot be read, the queue keeps its open times,
        and the calendar keeps the error.

        Args:
            actor: Who asks. Only an admin of the queue's course may sync it.
            queue_id: The queue.

        Returns:
            The calendar. Its `sync_error` tells if the sync failed.

        Raises:
            NotFoundError: The queue does not exist, or has no calendar.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        queue = await self._queues.load(
            actor, queue_id, QueueAction.sync_calendar
        )
        row = await self._row(queue.id)
        now = datetime.now(UTC)
        try:
            times = await self._open_times(
                row.url, title_pattern(row.pattern), queue, now
            )
        except CalendarSyncError as error:
            row.sync_error = str(error)
        else:
            await self._replace_open_times(queue, row, times, now)
        await self._db.flush()
        return _to_calendar(row)

    async def queues_with_calendars(self, actor: Actor) -> list[int]:
        """Return the queues that take their open times from a calendar.

        Args:
            actor: Who asks. Only a super user may list them.

        Returns:
            The ids of the queues, in order.

        Raises:
            PermissionDeniedError: The actor is not a super user.
        """
        await self._access.require_superuser(actor)
        ids = await self._db.scalars(
            select(models.QueueCalendar.queue_id).order_by(
                models.QueueCalendar.queue_id
            )
        )
        return list(ids)

    async def delete(self, actor: Actor, queue_id: int) -> None:
        """Stop taking a queue's open times from its calendar.

        The open times from the calendar that have not ended go. Those that
        have ended stay.

        Args:
            actor: Who asks. Only an admin of the queue's course may delete
                it.
            queue_id: The queue.

        Raises:
            NotFoundError: The queue does not exist, or has no calendar.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        queue = await self._queues.load(
            actor, queue_id, QueueAction.delete_calendar
        )
        row = await self._row(queue.id)
        now = datetime.now(UTC)
        await drop_ended_override(self._db, queue, now)
        await self._db.execute(
            delete(models.TimeInterval).where(
                models.TimeInterval.calendar_id == row.id,
                models.TimeInterval.end_time > now,
            )
        )
        await self._db.delete(row)
        await self._db.flush()
        queue.hours_source = None
        await self._db.flush()
        await announce_queue_change(self._db, queue.id)

    async def _row(self, queue_id: int) -> models.QueueCalendar:
        """Return the calendar row of a queue, or raise NotFoundError."""
        row = await self._db.scalar(
            select(models.QueueCalendar).where(
                models.QueueCalendar.queue_id == queue_id
            )
        )
        if row is None:
            msg = "This queue has no calendar"
            raise NotFoundError(msg)
        return row

    async def _open_times(
        self,
        url: str,
        pattern: regex.Pattern[str],
        queue: models.Queue,
        now: datetime,
    ) -> Times:
        """Return the merged times of the matching events ahead.

        The feed is read and matched in a worker thread, so that a large
        feed or a slow pattern does not stop the app from serving others.
        """
        feed = await self._feed.fetch(url)
        zone = ZoneInfo(queue.course.timezone)
        return await asyncio.to_thread(
            _matching_times, feed, pattern, zone, now
        )

    async def _replace_open_times(
        self,
        queue: models.Queue,
        row: models.QueueCalendar,
        times: Times,
        now: datetime,
    ) -> None:
        """Replace the calendar's open times that have not ended.

        The new times leave out any part that another open time of the queue
        already covers. The queue is signaled only when its open times
        change.
        """
        await drop_ended_override(self._db, queue, now)
        replaced = await self._db.execute(
            delete(models.TimeInterval)
            .where(
                models.TimeInterval.calendar_id == row.id,
                models.TimeInterval.end_time > now,
            )
            .returning(
                models.TimeInterval.start_time, models.TimeInterval.end_time
            )
        )
        old_times = set(replaced.tuples())
        if times:
            kept = await self._db.execute(
                select(
                    models.TimeInterval.start_time, models.TimeInterval.end_time
                ).where(
                    models.TimeInterval.queue_id == row.queue_id,
                    not_(models.TimeInterval.cancelled),
                    models.TimeInterval.end_time > times[0][0],
                )
            )
            times = _subtract(times, list(kept.tuples()))
        self._db.add_all(
            models.TimeInterval(
                queue_id=row.queue_id,
                calendar_id=row.id,
                start_time=start,
                end_time=end,
            )
            for start, end in times
        )
        if set(times) != old_times:
            await announce_queue_change(self._db, queue.id)
        row.synced_at = now
        row.sync_error = None


def _matching_times(
    feed: bytes, pattern: regex.Pattern[str], zone: ZoneInfo, now: datetime
) -> Times:
    """Return the merged times of the feed's matching events ahead.

    Raises:
        CalendarSyncError: The feed is not a calendar, or the pattern takes
            longer than `PATTERN_SECONDS` on the titles.
    """
    try:
        events = events_between(feed, now, now + SYNC_AHEAD, zone)
    except ValueError as error:
        msg = "The URL does not give a calendar"
        raise CalendarSyncError(msg) from error
    return _merge(
        (event.start, event.end) for event in _matching(events, pattern)
    )


def _matching(
    events: Sequence[CalendarEvent], pattern: regex.Pattern[str]
) -> list[CalendarEvent]:
    """Return the events whose titles the pattern finds, within the time.

    The pattern comes from a user, and some patterns take exponential time
    on some titles. The search releases the GIL, so other threads run.

    Raises:
        CalendarSyncError: The pattern takes longer than `PATTERN_SECONDS`
            on the titles.
    """
    deadline = time.monotonic() + PATTERN_SECONDS
    matching: list[CalendarEvent] = []
    for event in events:
        # A negative timeout means no limit, and 0 times out at once.
        remaining = max(deadline - time.monotonic(), 0)
        try:
            found = pattern.search(
                event.title, concurrent=True, timeout=remaining
            )
        except TimeoutError as error:
            msg = "The pattern takes too long to match the event titles"
            raise CalendarSyncError(msg) from error
        if found:
            matching.append(event)
    return matching


def _merge(times: Iterable[tuple[datetime, datetime]]) -> Times:
    """Join times that overlap or touch, in order."""
    merged: Times = []
    for start, end in sorted(times):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _subtract(times: Times, taken: Times) -> Times:
    """Remove the parts of `times` that `taken` covers."""
    result: Times = []
    for start, end in times:
        pieces = [(start, end)]
        for taken_start, taken_end in taken:
            pieces = [
                piece
                for piece_start, piece_end in pieces
                for piece in (
                    (piece_start, min(piece_end, taken_start)),
                    (max(piece_start, taken_end), piece_end),
                )
                if piece[0] < piece[1]
            ]
        result.extend(pieces)
    return result


def _to_calendar(row: models.QueueCalendar) -> QueueCalendar:
    """Copy a calendar row into a `QueueCalendar`."""
    return QueueCalendar(
        queue_id=row.queue_id,
        pattern=row.pattern,
        synced_at=row.synced_at,
        sync_error=row.sync_error,
    )
