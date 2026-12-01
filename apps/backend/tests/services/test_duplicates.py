import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.services.duplicates import refuse_duplicate
from app.services.errors import ConflictError


async def test_a_duplicate_is_a_conflict_with_the_given_message(
    db: AsyncSession,
) -> None:
    db.add(models.Course(name="EECS 280", timezone="America/Detroit"))
    await db.flush()

    with pytest.raises(ConflictError, match=r"^Taken$"):
        async with refuse_duplicate(db, models.COURSE_NAME_KEY, "Taken"):
            db.add(models.Course(name="EECS 280", timezone="America/Detroit"))
