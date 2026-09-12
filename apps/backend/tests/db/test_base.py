from sqlalchemy.ext.asyncio import AsyncSession

from app.models.course import Course


async def test_a_row_stores_when_it_was_made_with_its_time_zone(
    db: AsyncSession,
) -> None:
    course = Course(name="EECS 280", timezone="America/Detroit")
    db.add(course)
    await db.commit()
    await db.refresh(course)

    assert course.created_at.utcoffset() is not None
    assert course.updated_at.utcoffset() is not None
