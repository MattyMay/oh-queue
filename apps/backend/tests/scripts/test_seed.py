import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.roles import Role
from app.models.course import Course
from app.models.user import User as UserRow
from app.services.access import AccessService
from app.services.courses import CourseService
from app.services.users import find_row, to_user
from scripts.seed import SeedRefusedError, seed


def services(db: AsyncSession) -> tuple[CourseService, AccessService]:
    """The services the seed acts through, on the test database."""
    access = AccessService(db)
    return CourseService(db, access), access


def dev(config: Settings) -> Settings:
    """The test settings, with DEV_AUTH on."""
    return config.model_copy(update={"DEV_AUTH": True})


async def roles_of(
    db: AsyncSession, courses: CourseService, email: str
) -> list[tuple[str, Role]]:
    """The courses a user has a role in, as (name, role) pairs."""
    row = await find_row(db, email)
    assert row is not None
    return [
        (course.name, course.role)
        for course in await courses.list_with_roles(to_user(row))
    ]


async def test_the_seed_adds_the_sample_users_and_courses(
    db: AsyncSession, config: Settings
) -> None:
    courses, access = services(db)

    await seed(courses, access, dev(config))

    admin = await find_row(db, "admin@example.edu")
    assert admin is not None
    assert admin.is_superuser
    assert await roles_of(db, courses, "staff@example.edu") == [
        ("EECS 280", Role.staff),
        ("EECS 281", Role.admin),
    ]
    assert await roles_of(db, courses, "student@example.edu") == [
        ("EECS 280", Role.student),
        ("EECS 281", Role.student),
    ]
    names = (await db.scalars(select(Course.name).order_by(Course.name))).all()
    assert names == ["EECS 280", "EECS 281", "EECS 370"]


async def test_the_seed_refuses_without_dev_auth(
    db: AsyncSession, config: Settings
) -> None:
    courses, access = services(db)

    with pytest.raises(SeedRefusedError):
        await seed(courses, access, config)

    assert (await db.execute(select(UserRow))).first() is None


async def test_the_seed_refuses_a_database_with_courses(
    db: AsyncSession, config: Settings
) -> None:
    db.add(Course(name="EECS 183", timezone="America/Detroit"))
    await db.commit()
    courses, access = services(db)

    with pytest.raises(SeedRefusedError):
        await seed(courses, access, dev(config))

    assert (await db.execute(select(UserRow))).first() is None
