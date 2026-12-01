from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from asyncpg.exceptions import UniqueViolationError
from sqlalchemy import Index, PrimaryKeyConstraint, UniqueConstraint
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

type Unique = Index | UniqueConstraint | PrimaryKeyConstraint
"""A rule that no two rows may repeat a value."""


class DuplicateError(Exception):
    """A unique index or constraint refused a change."""


@asynccontextmanager
async def savepoint_unless_duplicate(
    db: AsyncSession, unique: Unique
) -> AsyncGenerator[None]:
    """Make a block's change in a savepoint, and refuse a duplicate.

    It first flushes the changes made before the block, outside the
    savepoint. The block's change ends with a flush. When `unique` refuses
    it, the savepoint rolls back, and the rest of the transaction stays as
    it was.

    Args:
        db: The session.
        unique: The index or constraint that may refuse the change.

    Raises:
        DuplicateError: `unique` refused the block's change.
        IntegrityError: Another rule refused the block's change, or a rule
            refused a change made before the block.
        ValueError: `unique` has no name, or is an index that is not unique.
    """
    if unique.name is None:
        msg = "A unique rule needs a name to match the database's error"
        raise ValueError(msg)
    if isinstance(unique, Index) and not unique.unique:
        msg = f"{unique.name} is not a unique index"
        raise ValueError(msg)
    await db.flush()
    try:
        async with db.begin_nested():
            yield
    except IntegrityError as error:
        if _refused_by(error) != unique.name:
            raise
        raise DuplicateError(unique.name) from error


def _refused_by(error: IntegrityError) -> str | None:
    """Return the name of the unique rule that raised an error, if one did."""
    # SQLAlchemy's asyncpg adapter keeps the driver's error as the cause.
    # Only the driver's error names the constraint.
    cause = error.orig.__cause__ if error.orig is not None else None
    if isinstance(cause, UniqueViolationError):
        return cause.constraint_name
    return None
