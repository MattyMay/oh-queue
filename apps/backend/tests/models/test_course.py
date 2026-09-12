import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.course import Course


async def test_the_database_refuses_a_name_in_another_case(
    db: AsyncSession,
) -> None:
    db.add(Course(name="EECS 280", timezone="America/Detroit"))
    await db.commit()
    db.add(Course(name="eecs 280", timezone="America/Detroit"))

    with pytest.raises(IntegrityError):
        await db.commit()
