from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.course import Course
from app.services.access import AccessService
from app.services.courses import CourseService
from app.services.system import SYSTEM


async def test_the_system_creates_a_course(db: AsyncSession) -> None:
    access = AccessService(db)

    course = await CourseService(db, access).create(
        SYSTEM, "EECS 280", ZoneInfo("America/Detroit")
    )

    row = (await db.execute(select(Course))).scalar_one()
    assert course.id == row.id
