"""When queues are open, from their hours and from what staff set by hand."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import (
    ColumnElement,
    Select,
    Subquery,
    and_,
    exists,
    false,
    func,
    not_,
    or_,
    select,
    true,
    union_all,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute, aliased

from app import models


@dataclass(frozen=True, slots=True, kw_only=True)
class Opening:
    """Whether a queue is open, and when that changes on its own.

    `open_by_hours` is what the queue's hours alone say. `next_change` is
    None when nothing ahead opens or closes the queue.
    """

    open: bool
    open_by_hours: bool
    next_change: datetime | None


async def read_openings(
    db: AsyncSession, queues: Sequence[models.Queue], now: datetime
) -> list[Opening]:
    """Return whether each queue is open.

    The hours decide, unless an override is in force. An override ends the
    first time that the hours open or close after staff set it.

    Args:
        db: The session.
        queues: The queues.
        now: The time to answer for.

    Returns:
        The opening of each queue, in order.
    """
    ended = await _ended_overrides(db, queues, now)
    changes = await _next_changes(db, queues, now)
    return [
        _opening(
            changes.get(queue.id, []),
            override=None if queue.id in ended else queue.override_open,
        )
        for queue in queues
    ]


async def drop_ended_override(
    db: AsyncSession, queue: models.Queue, now: datetime
) -> None:
    """Remove a queue's override when it has ended.

    Call it before a change that can delete an open time that has started.
    Without that open time, an override that it ended would hold again.

    Args:
        db: The session.
        queue: The queue.
        now: The time of the change.
    """
    if queue.id not in await _ended_overrides(db, [queue], now):
        return
    await db.execute(
        update(models.Queue)
        .where(
            models.Queue.id == queue.id,
            models.Queue.override_at == queue.override_at,
        )
        .values(override_open=None, override_at=None)
    )


def _opening(
    changes: Sequence[tuple[datetime, bool]], *, override: bool | None
) -> Opening:
    """Combine an override with the next changes that the hours make.

    Args:
        changes: The next two times that the hours open (True) or close
            (False) the queue. One is not enough, because it can be the one
            that ends the override and changes nothing.
        override: What staff set, or None when the hours decide.
    """
    open_by_hours = bool(changes) and not changes[0][1]
    is_open = open_by_hours if override is None else override
    return Opening(
        open=is_open,
        open_by_hours=open_by_hours,
        next_change=next(
            (at for at, opens in changes if opens is not is_open), None
        ),
    )


async def _ended_overrides(
    db: AsyncSession, queues: Sequence[models.Queue], now: datetime
) -> set[int]:
    """Return the ids of the queues whose override has ended."""
    changes = _changes([queue.id for queue in queues])
    since = [
        and_(
            changes.c.queue_id == queue.id,
            changes.c.at > queue.override_at,
            changes.c.at <= now,
        )
        for queue in queues
        if queue.override_at is not None
    ]
    if not since:
        return set()
    return set(await db.scalars(select(changes.c.queue_id).where(or_(*since))))


async def _next_changes(
    db: AsyncSession, queues: Sequence[models.Queue], now: datetime
) -> dict[int, list[tuple[datetime, bool]]]:
    """Return the next two changes that the hours of each queue make.

    Returns:
        For each queue id, the time of each change, and whether the queue
        opens then. A queue with no change ahead has no key.
    """
    changes = _changes([queue.id for queue in queues])
    ranked = (
        select(
            changes,
            func.row_number()
            .over(partition_by=changes.c.queue_id, order_by=changes.c.at)
            .label("place"),
        )
        .where(changes.c.at > now)
        .subquery()
    )
    rows = await db.execute(
        select(ranked.c.queue_id, ranked.c.at, ranked.c.opens)
        .where(ranked.c.place <= 2)  # noqa: PLR2004
        .order_by(ranked.c.queue_id, ranked.c.at)
    )
    found: dict[int, list[tuple[datetime, bool]]] = {}
    for queue_id, at, opens in rows:
        found.setdefault(queue_id, []).append((at, opens))
    return found


def _changes(queue_ids: Sequence[int]) -> Subquery:
    """Select each time that the hours of the queues open or close them.

    One open time can end when the next one starts. Then the queue stays
    open, so that time is not a change.
    """
    interval = models.TimeInterval
    other = aliased(models.TimeInterval)

    def edges(
        edge: InstrumentedAttribute[datetime],
        touching: InstrumentedAttribute[datetime],
        opens: ColumnElement[bool],
    ) -> Select[tuple[int, datetime, bool]]:
        return select(
            interval.queue_id, edge.label("at"), opens.label("opens")
        ).where(
            interval.queue_id.in_(queue_ids),
            not_(interval.cancelled),
            not_(
                exists().where(
                    other.queue_id == interval.queue_id,
                    not_(other.cancelled),
                    touching == edge,
                )
            ),
        )

    return union_all(
        edges(interval.start_time, other.end_time, true()),
        edges(interval.end_time, other.start_time, false()),
    ).subquery()
