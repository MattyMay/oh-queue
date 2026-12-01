from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.duplicates import DuplicateError, Unique, savepoint_unless_duplicate
from app.services.errors import ConflictError


@asynccontextmanager
async def refuse_duplicate(
    db: AsyncSession, unique: Unique, message: str
) -> AsyncGenerator[None]:
    """Make a block's change in a savepoint, and refuse a duplicate.

    Args:
        db: The session.
        unique: The index or constraint that may refuse the change.
        message: Why a duplicate is refused.

    Raises:
        ConflictError: `unique` refused the block's change.
        IntegrityError: Another rule refused the block's change, or a rule
            refused a change made before the block.
        ValueError: `unique` has no name, or is an index that is not unique.
    """
    try:
        async with savepoint_unless_duplicate(db, unique):
            yield
    except DuplicateError as error:
        raise ConflictError(message) from error
