"""Sync the calendar of every queue, once or again and again.

A calendar that cannot be read keeps its error, which admins can see, and
the sync goes on to the next one. Each calendar syncs in its own
transaction. Each run writes one log line, with the counts of its work.

Usage:
    uv run python -m scripts.sync_calendars              # once
    uv run python -m scripts.sync_calendars --every 900  # every 15 minutes
"""

import argparse
import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from app.core.config import get_settings
from app.core.log_lines import LogLine, configure_logging, job_line
from app.db.queries import count_queries
from app.db.session import engine, new_transaction
from app.services.access import AccessService
from app.services.calendars import CalendarService, HttpCalendarFeed
from app.services.courses import CourseService
from app.services.errors import NotFoundError
from app.services.queues import QueueService
from app.services.system import SYSTEM

type OpenCalendars = Callable[[], AbstractAsyncContextManager[CalendarService]]
"""Opens a transaction, and gives the calendar service that works in it."""


def main() -> int:
    """Run the command. Return the process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--every",
        type=float,
        metavar="SECONDS",
        help="sync again after this many seconds, until stopped",
    )
    configure_logging()
    count_queries()
    return asyncio.run(
        _run(parser.parse_args().every, get_settings().APP_VERSION)
    )


async def _run(every: float | None, version: str) -> int:
    """Sync once, or again and again. Return the process exit code."""
    try:
        while True:
            with job_line("sync_calendars", version):
                code = await sync_once(_open_calendars)
            if every is None:
                return code
            await asyncio.sleep(every)
    finally:
        await engine.dispose()


async def sync_once(open_calendars: OpenCalendars) -> int:
    """Sync every calendar, and note the counts on the log line.

    The line gets `calendars`, `calendars_failed`, and `failed_queue_ids`.
    A queue that loses its calendar while the sync runs is left out.

    Args:
        open_calendars: Opens a transaction for the list of calendars, and
            one for each calendar.

    Returns:
        The process exit code: 1 when a calendar could not be read.
    """
    async with open_calendars() as calendars:
        queue_ids = await calendars.queues_with_calendars(SYSTEM)
    synced = 0
    failed: list[int] = []
    for queue_id in queue_ids:
        async with open_calendars() as calendars:
            try:
                calendar = await calendars.sync(SYSTEM, queue_id)
            except NotFoundError:
                continue
        synced += 1
        if calendar.sync_error is not None:
            failed.append(queue_id)
    LogLine.current().add(
        calendars=synced,
        calendars_failed=len(failed),
        failed_queue_ids=failed,
    )
    return 1 if failed else 0


@asynccontextmanager
async def _open_calendars() -> AsyncGenerator[CalendarService]:
    """Open a transaction, and give the calendar service that works in it."""
    async with new_transaction() as db:
        access = AccessService(db)
        queues = QueueService(db, access, CourseService(db, access))
        yield CalendarService(db, access, queues, HttpCalendarFeed())


if __name__ == "__main__":
    raise SystemExit(main())
