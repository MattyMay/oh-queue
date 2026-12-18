import asyncio

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import Role
from app.db.session import transaction
from app.models.course import Course, CourseMember
from app.models.user import User as UserRow
from app.services.access import AccessService
from app.services.errors import PermissionDeniedError
from app.services.system import SYSTEM
from app.services.users import User, to_user

EMAIL = "ada@school.example"


async def add_user(
    db: AsyncSession, email: str = EMAIL, *, is_superuser: bool = False
) -> User:
    """Add a user."""
    row = UserRow(email=email, is_superuser=is_superuser)
    db.add(row)
    await db.commit()
    return to_user(row)


async def add_course(db: AsyncSession, name: str = "EECS 280") -> int:
    """Add a course. Return its id."""
    course = Course(name=name, timezone="America/Detroit")
    db.add(course)
    await db.commit()
    return course.id


async def test_a_super_user_is_an_admin_of_every_course(
    db: AsyncSession,
) -> None:
    user = await add_user(db, is_superuser=True)
    course_id = await add_course(db)

    assert await AccessService(db).role_in(user, course_id) is Role.admin


async def test_the_system_is_an_admin_of_every_course(db: AsyncSession) -> None:
    course_id = await add_course(db)

    assert await AccessService(db).role_in(SYSTEM, course_id) is Role.admin


async def test_a_super_user_outranks_their_own_membership(
    db: AsyncSession,
) -> None:
    user = await add_user(db, is_superuser=True)
    course_id = await add_course(db)
    db.add(
        CourseMember(course_id=course_id, user_id=user.id, role=Role.student)
    )
    await db.commit()

    assert await AccessService(db).role_in(user, course_id) is Role.admin


@pytest.mark.parametrize("role", list(Role))
async def test_a_member_has_their_role(db: AsyncSession, role: Role) -> None:
    user = await add_user(db)
    course_id = await add_course(db)
    db.add(CourseMember(course_id=course_id, user_id=user.id, role=role))
    await db.commit()

    assert await AccessService(db).role_in(user, course_id) is role


async def test_a_non_member_has_no_role(db: AsyncSession) -> None:
    user = await add_user(db)
    course_id = await add_course(db)

    assert await AccessService(db).role_in(user, course_id) is None


async def test_roles_lists_a_members_courses_only(db: AsyncSession) -> None:
    user = await add_user(db)
    staffed = await add_course(db, "EECS 280")
    taken = await add_course(db, "EECS 281")
    other = await add_user(db, "grace@school.example")
    theirs = await add_course(db, "EECS 370")
    db.add_all(
        [
            CourseMember(course_id=staffed, user_id=user.id, role=Role.staff),
            CourseMember(course_id=taken, user_id=user.id, role=Role.student),
            CourseMember(course_id=theirs, user_id=other.id, role=Role.admin),
        ]
    )
    await db.commit()

    roles = await AccessService(db).roles(user)

    assert roles == {staffed: Role.staff, taken: Role.student}


async def test_roles_gives_a_super_user_admin_in_every_course(
    db: AsyncSession,
) -> None:
    user = await add_user(db, is_superuser=True)
    first = await add_course(db, "EECS 280")
    second = await add_course(db, "EECS 281")
    db.add(CourseMember(course_id=first, user_id=user.id, role=Role.student))
    await db.commit()

    roles = await AccessService(db).roles(user)

    assert roles == {first: Role.admin, second: Role.admin}


async def test_roles_gives_the_system_admin_in_every_course(
    db: AsyncSession,
) -> None:
    course_id = await add_course(db)

    assert await AccessService(db).roles(SYSTEM) == {course_id: Role.admin}


async def test_highest_shared_role_is_the_highest_role_in_a_shared_course(
    db: AsyncSession,
) -> None:
    user = await add_user(db)
    other = await add_user(db, "grace@school.example")
    taken = await add_course(db, "EECS 280")
    staffed = await add_course(db, "EECS 281")
    not_shared = await add_course(db, "EECS 370")
    db.add_all(
        [
            CourseMember(course_id=taken, user_id=user.id, role=Role.student),
            CourseMember(course_id=taken, user_id=other.id, role=Role.student),
            CourseMember(course_id=staffed, user_id=user.id, role=Role.staff),
            CourseMember(
                course_id=staffed, user_id=other.id, role=Role.student
            ),
            CourseMember(
                course_id=not_shared, user_id=user.id, role=Role.admin
            ),
        ]
    )
    await db.commit()

    assert (
        await AccessService(db).highest_shared_role(user, other.id)
        is Role.staff
    )


async def test_highest_shared_role_is_none_without_a_shared_course(
    db: AsyncSession,
) -> None:
    user = await add_user(db)
    other = await add_user(db, "grace@school.example")
    mine = await add_course(db, "EECS 280")
    theirs = await add_course(db, "EECS 281")
    db.add_all(
        [
            CourseMember(course_id=mine, user_id=user.id, role=Role.admin),
            CourseMember(course_id=theirs, user_id=other.id, role=Role.student),
        ]
    )
    await db.commit()

    assert await AccessService(db).highest_shared_role(user, other.id) is None


async def test_highest_shared_role_gives_a_super_user_admin(
    db: AsyncSession,
) -> None:
    user = await add_user(db, is_superuser=True)
    other = await add_user(db, "grace@school.example")

    assert (
        await AccessService(db).highest_shared_role(user, other.id)
        is Role.admin
    )


async def test_a_super_user_passes_the_super_user_check(
    db: AsyncSession,
) -> None:
    user = await add_user(db, is_superuser=True)

    await AccessService(db).require_superuser(user)


async def test_the_system_passes_the_super_user_check(db: AsyncSession) -> None:
    await AccessService(db).require_superuser(SYSTEM)


async def test_the_super_user_check_refuses_everyone_else(
    db: AsyncSession,
) -> None:
    user = await add_user(db)

    with pytest.raises(PermissionDeniedError):
        await AccessService(db).require_superuser(user)


async def test_grant_makes_a_known_user_a_super_user(db: AsyncSession) -> None:
    db.add(UserRow(email=EMAIL, first_name="Ada"))
    await db.commit()

    async with transaction(db):
        await AccessService(db).grant_superuser(SYSTEM, EMAIL)

    row = (await db.execute(select(UserRow))).scalar_one()
    assert row.is_superuser
    assert row.first_name == "Ada"


async def test_grant_finds_a_known_user_by_an_address_in_another_case(
    db: AsyncSession,
) -> None:
    known = await add_user(db)

    async with transaction(db):
        user = await AccessService(db).grant_superuser(SYSTEM, EMAIL.upper())

    assert user.id == known.id
    assert (await db.execute(select(UserRow))).scalar_one().is_superuser


async def test_grant_adds_a_new_user(db: AsyncSession) -> None:
    async with transaction(db):
        user = await AccessService(db).grant_superuser(SYSTEM, EMAIL)

    row = (await db.execute(select(UserRow))).scalar_one()
    assert row.email == EMAIL
    assert row.is_superuser
    assert user.id == row.id


async def test_a_super_user_grants(db: AsyncSession) -> None:
    root = await add_user(db, "root@school.example", is_superuser=True)

    user = await AccessService(db).grant_superuser(root, EMAIL)

    assert user.is_superuser


async def test_only_a_super_user_grants(db: AsyncSession) -> None:
    user = await add_user(db)

    with pytest.raises(PermissionDeniedError):
        await AccessService(db).grant_superuser(user, "other@school.example")
    assert len((await db.execute(select(UserRow))).all()) == 1


async def test_revoke_takes_super_user_status(db: AsyncSession) -> None:
    await add_user(db, is_superuser=True)

    async with transaction(db):
        revoked = await AccessService(db).revoke_superuser(SYSTEM, EMAIL)
    assert revoked is not None

    row = (await db.execute(select(UserRow))).scalar_one()
    assert not row.is_superuser


async def test_revoke_finds_a_user_by_an_address_in_another_case(
    db: AsyncSession,
) -> None:
    await add_user(db, is_superuser=True)

    async with transaction(db):
        revoked = await AccessService(db).revoke_superuser(
            SYSTEM, EMAIL.upper()
        )

    assert revoked is not None
    assert not (await db.execute(select(UserRow))).scalar_one().is_superuser


async def test_only_a_super_user_revokes(db: AsyncSession) -> None:
    await add_user(db, "root@school.example", is_superuser=True)
    user = await add_user(db)

    with pytest.raises(PermissionDeniedError):
        await AccessService(db).revoke_superuser(user, "root@school.example")


async def test_a_super_user_does_not_revoke_themselves(
    db: AsyncSession,
) -> None:
    root = await add_user(db, "root@school.example", is_superuser=True)

    with pytest.raises(PermissionDeniedError):
        await AccessService(db).revoke_superuser(root, "root@school.example")
    row = await db.get_one(UserRow, root.id)
    assert row.is_superuser


async def test_a_super_user_revokes_another(db: AsyncSession) -> None:
    root = await add_user(db, "root@school.example", is_superuser=True)
    await add_user(db, is_superuser=True)

    revoked = await AccessService(db).revoke_superuser(root, EMAIL)

    assert revoked is not None
    assert not revoked.is_superuser


async def test_revoke_finds_no_unknown_user(db: AsyncSession) -> None:
    assert await AccessService(db).revoke_superuser(SYSTEM, EMAIL) is None
    assert (await db.execute(select(UserRow))).first() is None


async def test_grant_finds_a_user_another_transaction_adds_at_once(
    db: AsyncSession, other_db: AsyncSession
) -> None:
    other_db.add(UserRow(email=EMAIL))
    await other_db.flush()
    grant = asyncio.create_task(
        AccessService(db).grant_superuser(SYSTEM, EMAIL)
    )
    await _wait_for_a_lock(other_db)
    await other_db.commit()

    user = await grant

    assert await db.scalar(select(func.count()).select_from(UserRow)) == 1
    assert user.email == EMAIL


async def _wait_for_a_lock(db: AsyncSession) -> None:
    """Return when a session on the database waits for a lock.

    It polls `pg_locks`. `pg_stat_activity` does not work here: Postgres
    takes its snapshot once for each transaction, so a second read in the
    same transaction does not change.
    """
    for _ in range(200):
        waiting = await db.scalar(
            text("SELECT count(*) FROM pg_locks WHERE NOT granted")
        )
        if waiting:
            return
        await asyncio.sleep(0.01)
    pytest.fail("No session waited for a lock")
