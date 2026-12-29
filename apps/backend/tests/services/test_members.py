import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import Role
from app.models.course import Course, CourseMember
from app.models.user import User as UserRow
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.services.system import SYSTEM
from app.services.users import User, to_user
from tests.build import member_service


async def test_an_admin_adds_a_new_user_as_a_member(db: AsyncSession) -> None:
    course_id = await add_course(db)
    admin = await add_user(db, "admin@school.example")
    db.add(CourseMember(course_id=course_id, user_id=admin.id, role=Role.admin))
    await db.commit()

    await member_service(db).add(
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

    await member_service(db).add(
        SYSTEM, course_id, "Ada@School.example", Role.student
    )

    member = (await db.execute(select(CourseMember))).scalar_one()
    assert member.user_id == known.id


async def test_adding_a_member_stores_a_new_address_in_lowercase(
    db: AsyncSession,
) -> None:
    course_id = await add_course(db)

    await member_service(db).add(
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
        await member_service(db).add(
            staff, course_id, "new@school.example", Role.student
        )


async def test_a_member_is_not_added_twice(db: AsyncSession) -> None:
    course_id = await add_course(db)
    user = await add_user(db, "ada@school.example")
    db.add(CourseMember(course_id=course_id, user_id=user.id, role=Role.staff))
    await db.commit()

    with pytest.raises(ConflictError):
        await member_service(db).add(
            SYSTEM, course_id, "ada@school.example", Role.student
        )


async def test_adding_a_member_to_an_unknown_course(db: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await member_service(db).add(
            SYSTEM, 404, "ada@school.example", Role.student
        )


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


async def test_two_rosters_at_once_leave_the_students_of_one(
    db: AsyncSession, other_db: AsyncSession
) -> None:
    course_id = await add_course(db)
    await member_service(db).set_roster(
        SYSTEM, course_id, ["ada@school.example"]
    )
    second = asyncio.create_task(
        member_service(other_db).set_roster(
            SYSTEM, course_id, ["bob@school.example"]
        )
    )
    done, _pending = await asyncio.wait({second}, timeout=0.3)
    assert not done

    await db.commit()
    await second
    await other_db.commit()

    emails = await db.scalars(select(UserRow.email).join(CourseMember))
    assert list(emails) == ["bob@school.example"]
