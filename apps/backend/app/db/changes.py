"""Signals that tell each backend process when a queue changes.

A change sends a signal with Postgres `NOTIFY`. Postgres delivers it only
when the transaction commits, and drops it when the transaction rolls
back. Each backend process listens on one connection, and passes each
signal to the subscribers of its queue in that process.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

import asyncpg
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

CHANNEL = "queue_changed"
"""The Postgres channel of the signals."""

RECONNECT_DELAY = 1.0
"""How many seconds to wait between tries to listen again."""

logger = logging.getLogger(__name__)


async def announce_queue_change(session: AsyncSession, queue_id: int) -> None:
    """Signal that a queue changed, when the session's transaction commits.

    Args:
        session: The session whose transaction makes the change.
        queue_id: The queue that changed.
    """
    await session.execute(select(func.pg_notify(CHANNEL, str(queue_id))))


class QueueChanges:
    """Hears the signals of every queue, and passes each to its subscribers.

    It holds one connection. When the connection drops, it connects again,
    and then signals every subscriber, because it cannot know which signals
    it missed.
    """

    def __init__(self, database_url: str) -> None:
        """Prepare to listen. Nothing connects until `start`.

        Args:
            database_url: The SQLAlchemy URL of the database.
        """
        self._dsn = (
            make_url(database_url)
            .set(drivername="postgresql")
            .render_as_string(hide_password=False)
        )
        self._connection: asyncpg.Connection | None = None
        self._reconnect: asyncio.Task[None] | None = None
        self._subscribers: dict[int, set[asyncio.Queue[None]]] = {}

    async def start(self) -> None:
        """Connect, and start to listen."""
        await self._listen()

    async def stop(self) -> None:
        """Stop listening, and close the connection."""
        if self._reconnect is not None:
            self._reconnect.cancel()
            self._reconnect = None
        connection, self._connection = self._connection, None
        if connection is not None and not connection.is_closed():
            await connection.close()

    @asynccontextmanager
    async def subscribe(
        self, queue_id: int
    ) -> AsyncGenerator[AsyncIterator[None]]:
        """Receive the signals of one queue while the block runs.

        Signals that come while the subscriber is busy count as one.

        Args:
            queue_id: The queue.

        Yields:
            An iterator that gives one item for each signal.
        """
        pending: asyncio.Queue[None] = asyncio.Queue()
        self._subscribers.setdefault(queue_id, set()).add(pending)
        try:
            yield _drain(pending)
        finally:
            subscribers = self._subscribers[queue_id]
            subscribers.discard(pending)
            if not subscribers:
                del self._subscribers[queue_id]

    async def _listen(self) -> None:
        """Connect and listen on the channel."""
        connection = await asyncpg.connect(self._dsn)
        await connection.add_listener(CHANNEL, self._on_signal)
        connection.add_termination_listener(self._on_lost)
        self._connection = connection

    def _on_signal(
        self,
        _connection: object,
        _pid: int,
        _channel: str,
        payload: object,
        /,
    ) -> None:
        """Pass a signal to the subscribers of its queue."""
        for pending in self._subscribers.get(int(str(payload)), ()):
            _wake(pending)

    def _on_lost(self, _connection: object, /) -> None:
        """Start to connect again, unless the listener stopped."""
        if self._connection is None:
            return
        self._connection = None
        self._reconnect = asyncio.get_running_loop().create_task(
            self._listen_again()
        )

    async def _listen_again(self) -> None:
        """Connect until it works, then signal every subscriber."""
        while True:
            try:
                await self._listen()
            except (OSError, asyncpg.PostgresError) as error:
                logger.warning("Cannot listen for queue changes: %s", error)
                await asyncio.sleep(RECONNECT_DELAY)
                continue
            break
        self._reconnect = None
        for subscribers in self._subscribers.values():
            for pending in subscribers:
                _wake(pending)


async def _drain(pending: asyncio.Queue[None]) -> AsyncIterator[None]:
    """Give one item for each signal a subscriber receives."""
    while True:
        await pending.get()
        yield None


def _wake(pending: asyncio.Queue[None]) -> None:
    """Give a subscriber a signal, unless one already waits."""
    if pending.empty():
        pending.put_nowait(None)
