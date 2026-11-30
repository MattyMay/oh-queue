import enum
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import assert_never
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, delete, not_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.hours import HoursSource
from app.core.recurrence import Occurrence, Recurrence
from app.services.access import AccessService, Actor
from app.services.errors import ConflictError, NotFoundError
from app.services.queues import QueueAction, QueueService
from app.services.rules import Rule, is_admin


class ScheduleAction(enum.Enum):
    """What a reader may do to a schedule."""

    change = "change"
    delete = "delete"


@dataclass(frozen=True, slots=True, kw_only=True)
class Schedule:
    """A time when a queue opens again and again.

    The fields are those of a `Recurrence`, with the schedule's ids.
    `actions` holds what the actor who asked for it may do to it now.
    """

    id: int
    queue_id: int
    rule: str
    starts_at: datetime
    duration: timedelta
    actions: frozenset[ScheduleAction]


class ScheduleService:
    """Creates, changes, and deletes the schedules of queues.

    Each occurrence of a schedule becomes a time interval when the queue is
    open. The service keeps the intervals in step with the schedule.
    """

    def __init__(
        self, db: AsyncSession, access: AccessService, queues: QueueService
    ) -> None:
        self._db = db
        self._access = access
        self._queues = queues

    async def list_for_queue(
        self, actor: Actor, queue_id: int
    ) -> list[Schedule]:
        """Return the schedules of a queue, by when they start.

        Args:
            actor: Who asks. Any member of the queue's course may read them.
            queue_id: The queue.

        Returns:
            The schedules.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not a member of the course.
        """
        queue = await self._queues.load(
            actor, queue_id, QueueAction.read_schedules
        )
        rows = await self._db.scalars(
            select(models.QueueSchedule)
            .where(models.QueueSchedule.queue_id == queue.id)
            .order_by(models.QueueSchedule.starts_at, models.QueueSchedule.id)
        )
        actions = await self._actions(actor, queue)
        return [_to_schedule(row, actions) for row in rows]

    async def get(self, actor: Actor, schedule_id: int) -> Schedule:
        """Return a schedule.

        Args:
            actor: Who asks. Any member of the queue's course may read it.
            schedule_id: The schedule.

        Returns:
            The schedule.

        Raises:
            NotFoundError: The schedule does not exist.
            PermissionDeniedError: The actor is not a member of the course.
        """
        row = await self._row(schedule_id)
        queue = await self._queues.load(
            actor, row.queue_id, QueueAction.read_schedules
        )
        return _to_schedule(row, await self._actions(actor, queue))

    async def create(
        self, actor: Actor, queue_id: int, recurrence: Recurrence
    ) -> Schedule:
        """Add a schedule to a queue, with an interval for each occurrence.

        Args:
            actor: Who asks. Only an admin of the queue's course may add a
                schedule.
            queue_id: The queue.
            recurrence: When the queue opens, in the course's time zone.

        Returns:
            The schedule.

        Raises:
            NotFoundError: The queue does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
            ConflictError: The queue takes its open times from a calendar.
                Or an occurrence overlaps another open time of the queue, or
                another occurrence.
        """
        queue = await self._queues.load(
            actor, queue_id, QueueAction.add_schedule
        )
        occurrences = recurrence.occurrences(_zone(queue))
        await self._refuse_overlaps(queue.id, occurrences, keep=true())
        queue.hours_source = HoursSource.schedules
        await self._db.flush()
        row = models.QueueSchedule(
            queue_id=queue.id,
            rule=recurrence.rule,
            starts_at=recurrence.starts_at,
            duration=recurrence.duration,
        )
        self._db.add(row)
        await self._db.flush()
        self._add_intervals(row, occurrences)
        await self._db.flush()
        return _to_schedule(row, await self._actions(actor, queue))

    async def change(
        self, actor: Actor, schedule_id: int, recurrence: Recurrence
    ) -> Schedule:
        """Give a schedule a new recurrence.

        The schedule's intervals that have not started are replaced. Those
        that have started stay. A cancelled interval stays cancelled, and
        keeps its date from the new recurrence.

        Args:
            actor: Who asks. Only an admin of the queue's course may change
                it.
            schedule_id: The schedule.
            recurrence: When the queue opens, in the course's time zone.

        Returns:
            The schedule.

        Raises:
            NotFoundError: The schedule does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
            ConflictError: A new occurrence overlaps another open time of
                the queue, or another occurrence.
        """
        row, queue = await self._permit(
            actor, schedule_id, ScheduleAction.change
        )
        now = datetime.now(UTC)
        replaced = _replaced(row.id, now)
        taken = set(
            await self._db.scalars(
                select(models.TimeInterval.occurrence_date).where(
                    models.TimeInterval.schedule_id == row.id,
                    not_(replaced),
                )
            )
        )
        occurrences = [
            occurrence
            for occurrence in recurrence.occurrences(_zone(queue))
            if occurrence.start > now and occurrence.day not in taken
        ]
        await self._refuse_overlaps(queue.id, occurrences, keep=not_(replaced))
        await self._db.execute(delete(models.TimeInterval).where(replaced))
        row.rule = recurrence.rule
        row.starts_at = recurrence.starts_at
        row.duration = recurrence.duration
        self._add_intervals(row, occurrences)
        await self._db.flush()
        return _to_schedule(row, await self._actions(actor, queue))

    async def delete(self, actor: Actor, schedule_id: int) -> None:
        """Delete a schedule, and its intervals that have not started.

        The intervals that have started stay, as one-off intervals. When the
        queue has no schedule left, it may take a calendar.

        Args:
            actor: Who asks. Only an admin of the queue's course may delete
                it.
            schedule_id: The schedule.

        Raises:
            NotFoundError: The schedule does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        row, queue = await self._permit(
            actor, schedule_id, ScheduleAction.delete
        )
        future = and_(
            models.TimeInterval.schedule_id == row.id,
            models.TimeInterval.start_time > datetime.now(UTC),
        )
        await self._db.execute(delete(models.TimeInterval).where(future))
        await self._db.delete(row)
        await self._db.flush()
        remaining = await self._db.scalar(
            select(models.QueueSchedule.id).where(
                models.QueueSchedule.queue_id == queue.id
            )
        )
        if remaining is None:
            queue.hours_source = None
        await self._db.flush()

    async def _refuse_overlaps(
        self,
        queue_id: int,
        occurrences: list[Occurrence],
        keep: ColumnElement[bool],
    ) -> None:
        """Raise ConflictError when new occurrences overlap.

        Args:
            queue_id: The queue the occurrences are for.
            occurrences: The new occurrences, in order.
            keep: Which of the queue's intervals stay. The others are about
                to be replaced, so they do not count.
        """
        if not occurrences:
            return
        existing = await self._db.execute(
            select(
                models.TimeInterval.start_time, models.TimeInterval.end_time
            ).where(
                models.TimeInterval.queue_id == queue_id,
                not_(models.TimeInterval.cancelled),
                models.TimeInterval.start_time < occurrences[-1].end,
                models.TimeInterval.end_time > occurrences[0].start,
                keep,
            )
        )
        times = [(o.start, o.end) for o in occurrences]
        overlap = _first_overlap([*times, *existing.tuples()])
        if overlap is not None:
            day = overlap.astimezone(occurrences[0].start.tzinfo).date()
            msg = f"The queue is already open at this time on {day}"
            raise ConflictError(msg)

    def _add_intervals(
        self, row: models.QueueSchedule, occurrences: list[Occurrence]
    ) -> None:
        """Add an interval for each occurrence of a schedule."""
        self._db.add_all(
            models.TimeInterval(
                queue_id=row.queue_id,
                schedule_id=row.id,
                occurrence_date=occurrence.day,
                start_time=occurrence.start,
                end_time=occurrence.end,
            )
            for occurrence in occurrences
        )

    async def _permit(
        self, actor: Actor, schedule_id: int, action: ScheduleAction
    ) -> tuple[models.QueueSchedule, models.Queue]:
        """Load a schedule and its queue, when the action's rule allows it.

        Raises:
            NotFoundError: The schedule does not exist.
            PermissionDeniedError: The rule refuses the actor.
        """
        row = await self._row(schedule_id)
        queue = await self._queues.load(
            actor, row.queue_id, QueueAction.read_schedules
        )
        role = await self._access.role_in(actor, queue.course_id)
        _rule(action).check(actor, role, None, action.value)
        return row, queue

    async def _actions(
        self, actor: Actor, queue: models.Queue
    ) -> frozenset[ScheduleAction]:
        """Return what an actor may do to the schedules of a queue."""
        role = await self._access.role_in(actor, queue.course_id)
        return frozenset(
            action
            for action in ScheduleAction
            if _rule(action).allows(actor, role, None)
        )

    async def _row(self, schedule_id: int) -> models.QueueSchedule:
        """Return the row of a schedule, or raise NotFoundError."""
        row = await self._db.get(models.QueueSchedule, schedule_id)
        if row is None:
            msg = "Schedule not found"
            raise NotFoundError(msg)
        return row


def _replaced(schedule_id: int, now: datetime) -> ColumnElement[bool]:
    """Select the intervals of a schedule that a change replaces."""
    return and_(
        models.TimeInterval.schedule_id.is_not_distinct_from(schedule_id),
        models.TimeInterval.start_time > now,
        not_(models.TimeInterval.cancelled),
    )


def _zone(queue: models.Queue) -> ZoneInfo:
    """Return the time zone of a queue's course, which must be loaded."""
    return ZoneInfo(queue.course.timezone)


def _first_overlap(
    times: Iterable[tuple[datetime, datetime]],
) -> datetime | None:
    """Return where the first overlap starts, or None when none overlap."""
    latest_end: datetime | None = None
    for start, end in sorted(times):
        if latest_end is not None and start < latest_end:
            return start
        latest_end = end if latest_end is None else max(latest_end, end)
    return None


def _rule(action: ScheduleAction) -> Rule[None]:
    """Return who may take an action on a schedule."""
    match action:
        case ScheduleAction.change | ScheduleAction.delete:
            rule = Rule[None](who=is_admin)
        case _:
            assert_never(action)
    return rule


def _to_schedule(
    row: models.QueueSchedule, actions: frozenset[ScheduleAction]
) -> Schedule:
    """Copy a schedule row into a `Schedule`, with what an actor may do."""
    return Schedule(
        id=row.id,
        queue_id=row.queue_id,
        rule=row.rule,
        starts_at=row.starts_at,
        duration=row.duration,
        actions=actions,
    )
