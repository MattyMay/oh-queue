from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import Role
from app.models.course import Course, CourseMember
from app.models.user import User as UserRow
from app.services.access import AccessService
from app.services.courses import CourseService
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.services.system import SYSTEM
from app.services.users import User, to_user


async def test_the_system_creates_a_course(db: AsyncSession) -> None:
    access = AccessService(db)

    course = await CourseService(db, access).create(
        SYSTEM, "EECS 280", ZoneInfo("America/Detroit")
    )

    row = (await db.execute(select(Course))).scalar_one()
    assert course.id == row.id


async def add_course(db: AsyncSession) -> int:
    """Add a course. Return its id."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    db.add(course)
    await db.commit()
    return course.id


async def add_user(db: AsyncSession, email: str) -> User:
    """Add a user."""
    row = UserRow(email=email)
    db.add(row)
    await db.commit()
    return to_user(row)


def service(db: AsyncSession) -> CourseService:
    """The course service, on the test database."""
    return CourseService(db, AccessService(db))


async def test_an_admin_adds_a_new_user_as_a_member(db: AsyncSession) -> None:
    course_id = await add_course(db)
    admin = await add_user(db, "admin@school.example")
    db.add(CourseMember(course_id=course_id, user_id=admin.id, role=Role.admin))
    await db.commit()

    await service(db).add_member(
        admin, course_id, "new@school.example", Role.staff
    )

    member = (
        await db.execute(
            select(CourseMember)
            .join(CourseMember.user)
            .where(UserRow.email == "new@school.example")
        )
    ).scalar_one()
    assert member.course_id == course_id
    assert member.role is Role.staff


async def test_adding_a_member_finds_a_known_user_by_another_case(
    db: AsyncSession,
) -> None:
    course_id = await add_course(db)
    known = await add_user(db, "ada@school.example")

    await service(db).add_member(
        SYSTEM, course_id, "Ada@School.example", Role.student
    )

    member = (await db.execute(select(CourseMember))).scalar_one()
    assert member.user_id == known.id


async def test_adding_a_member_stores_a_new_address_in_lowercase(
    db: AsyncSession,
) -> None:
    course_id = await add_course(db)

    await service(db).add_member(
        SYSTEM, course_id, "New@School.example", Role.student
    )

    user = (await db.execute(select(UserRow))).scalar_one()
    assert user.email == "new@school.example"


async def test_a_staff_member_does_not_add_members(db: AsyncSession) -> None:
    course_id = await add_course(db)
    staff = await add_user(db, "staff@school.example")
    db.add(CourseMember(course_id=course_id, user_id=staff.id, role=Role.staff))
    await db.commit()

    with pytest.raises(PermissionDeniedError):
        await service(db).add_member(
            staff, course_id, "new@school.example", Role.student
        )


async def test_a_member_is_not_added_twice(db: AsyncSession) -> None:
    course_id = await add_course(db)
    user = await add_user(db, "ada@school.example")
    db.add(CourseMember(course_id=course_id, user_id=user.id, role=Role.staff))
    await db.commit()

    with pytest.raises(ConflictError):
        await service(db).add_member(
            SYSTEM, course_id, "ada@school.example", Role.student
        )


async def test_adding_a_member_to_an_unknown_course(db: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await service(db).add_member(
            SYSTEM, 404, "ada@school.example", Role.student
        )
