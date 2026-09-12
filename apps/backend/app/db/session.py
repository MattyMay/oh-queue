from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
)


def session_factory(bind: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Build the factory for every session the app and its tests open.

    Args:
        bind: The engine the sessions connect through.

    Returns:
        A factory for sessions that keep loaded values after a commit, and
        that send pending changes to the database only on `flush` or
        `commit`.
    """
    return async_sessionmaker(
        bind=bind, expire_on_commit=False, autoflush=False
    )


AsyncSessionLocal = session_factory(engine)


@asynccontextmanager
async def new_transaction() -> AsyncGenerator[AsyncSession]:
    """Open a session whose block is one transaction.

    Yields:
        The session. It commits when the block ends, and rolls back when
        the block raises.
    """
    async with AsyncSessionLocal() as session, transaction(session):
        yield session


@asynccontextmanager
async def transaction(session: AsyncSession) -> AsyncGenerator[AsyncSession]:
    """Make a block one transaction on a session that is already open.

    Args:
        session: The session.

    Yields:
        The session. It commits when the block ends, and rolls back when
        the block raises.
    """
    try:
        yield session
    except BaseException:
        await session.rollback()
        raise
    await session.commit()
