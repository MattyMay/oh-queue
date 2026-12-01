import pytest
from sqlalchemy import Index, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.db.duplicates import DuplicateError, savepoint_unless_duplicate


async def test_a_change_that_repeats_a_row_raises_and_keeps_the_transaction(
    db: AsyncSession,
) -> None:
    db.add(models.Course(name="EECS 280", timezone="America/Detroit"))
    await db.flush()

    with pytest.raises(DuplicateError):
        async with savepoint_unless_duplicate(db, models.COURSE_NAME_KEY):
            db.add(models.Course(name="eecs 280", timezone="America/Detroit"))

    names = await db.scalars(select(models.Course.name))
    assert list(names) == ["EECS 280"]


async def test_a_change_that_repeats_no_row_is_kept(db: AsyncSession) -> None:
    async with savepoint_unless_duplicate(db, models.COURSE_NAME_KEY):
        db.add(models.Course(name="EECS 280", timezone="America/Detroit"))
    await db.commit()

    count = await db.scalar(select(func.count()).select_from(models.Course))
    assert count == 1


async def test_a_duplicate_under_another_index_goes_through(
    db: AsyncSession,
) -> None:
    db.add(models.Course(name="EECS 280", timezone="America/Detroit"))
    await db.flush()

    with pytest.raises(IntegrityError):
        async with savepoint_unless_duplicate(db, models.USER_EMAIL_KEY):
            db.add(models.Course(name="EECS 280", timezone="America/Detroit"))


async def test_an_index_that_is_not_unique_is_refused(db: AsyncSession) -> None:
    with pytest.raises(ValueError, match="not_unique"):
        async with savepoint_unless_duplicate(db, Index("not_unique")):
            pass
