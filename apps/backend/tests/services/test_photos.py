from itertools import count

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.photos import PhotoTypeError
from app.core.roles import Role
from app.models.course import Course, CourseMember
from app.models.user import User as UserRow
from app.models.user_photo import UserPhoto
from app.services.errors import NotFoundError, PermissionDeniedError
from app.services.photos import PhotoAction
from app.services.users import User, to_user
from tests.build import photo_service
from tests.conftest import FakePhoto

_course_numbers = count(280)


async def add_user(
    db: AsyncSession,
    email: str = "ada@school.example",
    *,
    is_superuser: bool = False,
) -> User:
    """Add a user."""
    row = UserRow(email=email, is_superuser=is_superuser)
    db.add(row)
    await db.commit()
    return to_user(row)


async def add_course(db: AsyncSession, *members: tuple[User, Role]) -> None:
    """Add a course with members, each with their role."""
    course = Course(
        name=f"EECS {next(_course_numbers)}", timezone="America/Detroit"
    )
    db.add(course)
    await db.flush()
    db.add_all(
        CourseMember(course_id=course.id, user_id=user.id, role=role)
        for user, role in members
    )
    await db.commit()


async def store_photo(db: AsyncSession, user: User) -> None:
    """Store a photo of a user."""
    db.add(UserPhoto(user_id=user.id, data=b"ada", content_type="image/png"))
    await db.commit()


async def stored_photos(db: AsyncSession) -> list[UserPhoto]:
    """Return every stored photo."""
    return list((await db.scalars(select(UserPhoto))).all())


async def test_replace_stores_the_photo(db: AsyncSession) -> None:
    user = await add_user(db)

    await photo_service(db).replace(
        user, user.id, FakePhoto(b"ada", "image/png")
    )

    [photo] = await stored_photos(db)
    assert photo.user_id == user.id
    assert photo.data == b"ada"
    assert photo.content_type == "image/png"


async def test_replace_puts_the_new_photo_in_place_of_the_stored_one(
    db: AsyncSession,
) -> None:
    user = await add_user(db)
    await photo_service(db).replace(user, user.id, FakePhoto(b"old"))

    await photo_service(db).replace(
        user, user.id, FakePhoto(b"new", "image/webp")
    )

    [photo] = await stored_photos(db)
    assert photo.data == b"new"
    assert photo.content_type == "image/webp"


async def test_replace_with_no_photo_removes_the_stored_one(
    db: AsyncSession,
) -> None:
    user = await add_user(db)
    await photo_service(db).replace(user, user.id, FakePhoto(b"old"))

    await photo_service(db).replace(user, user.id, None)

    assert await stored_photos(db) == []


async def test_replace_refuses_a_photo_of_a_type_the_app_does_not_serve(
    db: AsyncSession,
) -> None:
    user = await add_user(db)

    with pytest.raises(PhotoTypeError):
        await photo_service(db).replace(
            user, user.id, FakePhoto(b"<svg/>", "image/svg+xml")
        )

    assert await stored_photos(db) == []


async def test_another_user_may_not_replace_a_users_photo(
    db: AsyncSession,
) -> None:
    student = await add_user(db)
    staff = await add_user(db, "grace@school.example")
    await add_course(db, (student, Role.student), (staff, Role.staff))

    with pytest.raises(PermissionDeniedError):
        await photo_service(db).replace(staff, student.id, FakePhoto(b"new"))

    assert await stored_photos(db) == []


async def test_a_user_reads_their_own_photo(db: AsyncSession) -> None:
    user = await add_user(db)
    await store_photo(db, user)

    photo = await photo_service(db).read(user, user.id)

    assert photo.data == b"ada"
    assert photo.content_type == "image/png"


@pytest.mark.parametrize("role", [Role.staff, Role.admin])
async def test_staff_of_a_course_the_user_is_in_read_their_photo(
    db: AsyncSession, role: Role
) -> None:
    student = await add_user(db)
    staff = await add_user(db, "grace@school.example")
    await add_course(db, (student, Role.student), (staff, role))
    await store_photo(db, student)

    photo = await photo_service(db).read(staff, student.id)

    assert photo.data == b"ada"


async def test_a_super_user_reads_any_users_photo(db: AsyncSession) -> None:
    user = await add_user(db)
    superuser = await add_user(db, "grace@school.example", is_superuser=True)
    await store_photo(db, user)

    photo = await photo_service(db).read(superuser, user.id)

    assert photo.data == b"ada"


async def test_a_student_may_not_read_another_students_photo(
    db: AsyncSession,
) -> None:
    student = await add_user(db)
    classmate = await add_user(db, "grace@school.example")
    await add_course(db, (student, Role.student), (classmate, Role.student))
    await store_photo(db, student)

    with pytest.raises(PermissionDeniedError):
        await photo_service(db).read(classmate, student.id)


async def test_staff_of_another_course_may_not_read_a_users_photo(
    db: AsyncSession,
) -> None:
    student = await add_user(db)
    staff = await add_user(db, "grace@school.example")
    await add_course(db, (student, Role.student))
    await add_course(db, (staff, Role.staff))
    await store_photo(db, student)

    with pytest.raises(PermissionDeniedError):
        await photo_service(db).read(staff, student.id)


async def test_read_refuses_a_reader_before_it_tells_whether_a_photo_exists(
    db: AsyncSession,
) -> None:
    user = await add_user(db)
    stranger = await add_user(db, "grace@school.example")

    with pytest.raises(PermissionDeniedError):
        await photo_service(db).read(stranger, user.id)


async def test_read_finds_no_photo_when_the_app_has_none(
    db: AsyncSession,
) -> None:
    user = await add_user(db)

    with pytest.raises(NotFoundError):
        await photo_service(db).read(user, user.id)


async def test_a_user_may_read_their_stored_photo(db: AsyncSession) -> None:
    user = await add_user(db)
    await store_photo(db, user)

    actions = await photo_service(db).allowed_actions(user, user.id)

    assert PhotoAction.read in actions


async def test_no_one_may_read_a_photo_the_app_does_not_have(
    db: AsyncSession,
) -> None:
    user = await add_user(db)

    actions = await photo_service(db).allowed_actions(user, user.id)

    assert PhotoAction.read not in actions
