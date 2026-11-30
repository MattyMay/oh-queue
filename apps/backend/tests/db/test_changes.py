import asyncio
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.changes import QueueChanges, announce_queue_change
from app.db.session import transaction

WAIT = 2.0
"""How many seconds a test waits for a signal that must come."""

QUIET = 0.2
"""How many seconds a test waits to see that no signal comes."""


async def test_a_subscriber_hears_a_committed_change_to_its_queue(
    db: AsyncSession, queue_changes: QueueChanges
) -> None:
    async with queue_changes.subscribe(1) as signals:
        async with transaction(db):
            await announce_queue_change(db, 1)

        await _next(signals)


async def test_a_subscriber_does_not_hear_another_queue(
    db: AsyncSession, queue_changes: QueueChanges
) -> None:
    async with queue_changes.subscribe(1) as signals:
        async with transaction(db):
            await announce_queue_change(db, 2)

        await _silence(signals)


async def test_a_rolled_back_change_sends_no_signal(
    db: AsyncSession, queue_changes: QueueChanges
) -> None:
    async with queue_changes.subscribe(1) as signals:
        await announce_queue_change(db, 1)
        await db.rollback()

        await _silence(signals)


async def test_signals_that_wait_count_as_one(
    db: AsyncSession, queue_changes: QueueChanges
) -> None:
    async with (
        queue_changes.subscribe(1) as signals,
        queue_changes.subscribe(2) as marker,
    ):
        for queue_id in [1, 1, 2]:
            async with transaction(db):
                await announce_queue_change(db, queue_id)
        await _next(marker)

        await _next(signals)
        await _silence(signals)


async def test_every_subscriber_hears_its_queue(
    db: AsyncSession, queue_changes: QueueChanges
) -> None:
    async with (
        queue_changes.subscribe(1) as first,
        queue_changes.subscribe(1) as second,
    ):
        async with transaction(db):
            await announce_queue_change(db, 1)

        await _next(first)
        await _next(second)


async def test_a_lost_connection_signals_everyone_and_listens_again(
    db: AsyncSession, queue_changes: QueueChanges
) -> None:
    async with queue_changes.subscribe(1) as signals:
        async with transaction(db):
            await db.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = current_database() "
                    "AND query LIKE 'LISTEN%'"
                )
            )

        await _next(signals)
        async with transaction(db):
            await announce_queue_change(db, 1)
        await _next(signals)


async def _next(signals: AsyncIterator[None]) -> None:
    """Wait for the next signal. Fail when none comes in time."""
    await asyncio.wait_for(anext(signals), WAIT)


async def _silence(signals: AsyncIterator[None]) -> None:
    """Fail when a signal comes soon."""
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(anext(signals), QUIET)
