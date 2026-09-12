import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import transaction
from app.models.course import Course


class _BlockFailedError(Exception):
    """Ends a block the way any error does."""


async def test_a_transaction_commits_when_its_block_ends(
    db: AsyncSession, other_db: AsyncSession
) -> None:
    async with transaction(db):
        db.add(Course(name="EECS 280", timezone="America/Detroit"))

    assert await other_db.scalar(select(Course.name)) == "EECS 280"


async def test_a_transaction_rolls_back_when_its_block_raises(
    db: AsyncSession,
) -> None:
    with pytest.raises(_BlockFailedError):
        await _add_course_then_fail(db)

    assert await db.scalar(select(Course.name)) is None


async def _add_course_then_fail(db: AsyncSession) -> None:
    """Add a course in a transaction, then raise before it ends."""
    async with transaction(db):
        db.add(Course(name="EECS 280", timezone="America/Detroit"))
        await db.flush()
        raise _BlockFailedError
