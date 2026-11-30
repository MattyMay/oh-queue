import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import Role
from app.core.security import SESSION_COOKIE_NAME, create_session_token
from app.models.course import Course, CourseMember
from app.models.user import User
from tests.conftest import TEST_SETTINGS

COURSES_URL = "/api/v1/courses"
TIMEZONE = "America/Detroit"


async def sign_in(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    *,
    is_superuser: bool = False,
) -> User:
    """Add a user and sign the client in as them."""
    user = User(email="tester@school.example", is_superuser=is_superuser)
    db.add(user)
    await db.commit()
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )
    return user


async def add_course(db: AsyncSession, name: str = "EECS 280") -> Course:
    """Add a course."""
    course = Course(name=name, timezone=TIMEZONE)
    db.add(course)
    await db.commit()
    return course


async def test_a_super_user_creates_a_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)

    resp = await client.post(
        COURSES_URL,
        json={"name": "  EECS 280 ", "timezone": "America/Los_Angeles"},
    )

    assert resp.status_code == 201
    course = (await db.execute(select(Course))).scalar_one()
    assert course.name == "EECS 280"
    assert course.timezone == "America/Los_Angeles"
    assert resp.json() == {
        "id": course.id,
        "name": "EECS 280",
        "timezone": "America/Los_Angeles",
    }
    assert resp.headers["location"] == f"{COURSES_URL}/{course.id}"


@pytest.mark.parametrize("name", ["EECS 280", " EECS 280 ", "eecs 280"])
async def test_two_courses_do_not_share_a_name(
    client: httpx2.AsyncClient, db: AsyncSession, name: str
) -> None:
    await sign_in(client, db, is_superuser=True)
    await add_course(db, "EECS 280")

    resp = await client.post(
        COURSES_URL, json={"name": name, "timezone": TIMEZONE}
    )

    assert resp.status_code == 409
    assert len((await db.execute(select(Course))).all()) == 1


async def test_courses_with_different_names(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)
    await add_course(db, "EECS 280")

    resp = await client.post(
        COURSES_URL, json={"name": "EECS 281", "timezone": TIMEZONE}
    )

    assert resp.status_code == 201
    assert len((await db.execute(select(Course))).all()) == 2


@pytest.mark.parametrize("name", ["", "   ", "x" * 201])
async def test_a_course_needs_a_name(
    client: httpx2.AsyncClient, db: AsyncSession, name: str
) -> None:
    await sign_in(client, db, is_superuser=True)

    resp = await client.post(
        COURSES_URL, json={"name": name, "timezone": TIMEZONE}
    )

    assert resp.status_code == 422
    assert (await db.execute(select(Course))).first() is None


@pytest.mark.parametrize(
    "body",
    [
        {"name": "EECS 280"},
        {"name": "EECS 280", "timezone": "Mars/Olympus"},
        {"name": "EECS 280", "timezone": "-04:00"},
        {"name": "EECS 280", "timezone": ""},
    ],
)
async def test_a_course_needs_a_known_timezone(
    client: httpx2.AsyncClient, db: AsyncSession, body: dict[str, str]
) -> None:
    await sign_in(client, db, is_superuser=True)

    resp = await client.post(COURSES_URL, json=body)

    assert resp.status_code == 422
    assert (await db.execute(select(Course))).first() is None


async def test_only_a_super_user_creates_a_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db)

    resp = await client.post(
        COURSES_URL, json={"name": "EECS 280", "timezone": TIMEZONE}
    )

    assert resp.status_code == 403
    assert (await db.execute(select(Course))).first() is None


async def test_a_super_user_deletes_a_course_and_its_members(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    user = await sign_in(client, db, is_superuser=True)
    course = await add_course(db)
    db.add(CourseMember(course_id=course.id, user_id=user.id, role=Role.staff))
    await db.commit()
    db.expunge_all()

    resp = await client.delete(f"{COURSES_URL}/{course.id}")

    assert resp.status_code == 204
    assert (await db.execute(select(Course))).first() is None
    assert (await db.execute(select(CourseMember))).first() is None


async def test_deleting_an_unknown_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)

    resp = await client.delete(f"{COURSES_URL}/404")

    assert resp.status_code == 404


async def test_a_course_admin_does_not_delete_a_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    user = await sign_in(client, db)
    course = await add_course(db)
    db.add(CourseMember(course_id=course.id, user_id=user.id, role=Role.admin))
    await db.commit()

    resp = await client.delete(f"{COURSES_URL}/{course.id}")

    assert resp.status_code == 403
    assert (await db.execute(select(Course))).first() is not None


async def test_a_member_reads_their_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    user = await sign_in(client, db)
    course = await add_course(db)
    db.add(
        CourseMember(course_id=course.id, user_id=user.id, role=Role.student)
    )
    await db.commit()

    resp = await client.get(f"{COURSES_URL}/{course.id}")

    assert resp.status_code == 200
    assert resp.json() == {
        "id": course.id,
        "name": "EECS 280",
        "timezone": TIMEZONE,
    }


async def test_a_super_user_reads_any_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)
    course = await add_course(db)

    resp = await client.get(f"{COURSES_URL}/{course.id}")

    assert resp.status_code == 200


async def test_a_non_member_does_not_read_a_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db)
    course = await add_course(db)

    resp = await client.get(f"{COURSES_URL}/{course.id}")

    assert resp.status_code == 403


async def test_reading_an_unknown_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)

    resp = await client.get(f"{COURSES_URL}/404")

    assert resp.status_code == 404


async def test_a_user_lists_the_courses_they_have_a_role_in(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    user = await sign_in(client, db)
    staffed = await add_course(db, "EECS 280")
    taken = await add_course(db, "EECS 281")
    theirs = await add_course(db, "EECS 370")
    other = User(email="other@school.example")
    db.add(other)
    await db.commit()
    db.add_all(
        [
            CourseMember(
                course_id=staffed.id, user_id=user.id, role=Role.staff
            ),
            CourseMember(
                course_id=taken.id, user_id=user.id, role=Role.student
            ),
            CourseMember(
                course_id=theirs.id, user_id=other.id, role=Role.admin
            ),
        ]
    )
    await db.commit()

    resp = await client.get(COURSES_URL)

    assert resp.status_code == 200
    assert resp.json()["data"] == [
        {"id": staffed.id, "name": "EECS 280", "role": "Staff"},
        {"id": taken.id, "name": "EECS 281", "role": "Student"},
    ]


async def test_a_super_user_lists_every_course_as_admin(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)
    first = await add_course(db, "EECS 280")
    second = await add_course(db, "EECS 281")

    resp = await client.get(COURSES_URL)

    assert resp.json()["data"] == [
        {"id": first.id, "name": "EECS 280", "role": "Admin"},
        {"id": second.id, "name": "EECS 281", "role": "Admin"},
    ]


async def test_the_course_list_is_in_name_order_in_any_letter_case(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)
    for name in ["Math 115", "eecs 183", "EECS 280"]:
        await add_course(db, name)

    resp = await client.get(COURSES_URL)

    assert [course["name"] for course in resp.json()["data"]] == [
        "eecs 183",
        "EECS 280",
        "Math 115",
    ]


async def test_an_admin_adds_a_member(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    admin = await sign_in(client, db)
    course = await add_course(db)
    db.add(CourseMember(course_id=course.id, user_id=admin.id, role=Role.admin))
    await db.commit()

    resp = await client.post(
        f"{COURSES_URL}/{course.id}/members",
        json={"email": " ada@school.example ", "role": "Staff"},
    )

    assert resp.status_code == 201
    assert resp.json()["course_id"] == course.id
    assert resp.json()["user"]["email"] == "ada@school.example"
    assert resp.json()["role"] == "Staff"
    member = (
        await db.execute(
            select(CourseMember).where(
                CourseMember.user_id == resp.json()["user"]["id"]
            )
        )
    ).scalar_one()
    assert member.role is Role.staff
    assert resp.headers["location"] == (
        f"{COURSES_URL}/{course.id}/members/{member.user_id}"
    )


async def test_staff_do_not_add_members(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    staff = await sign_in(client, db)
    course = await add_course(db)
    db.add(CourseMember(course_id=course.id, user_id=staff.id, role=Role.staff))
    await db.commit()

    resp = await client.post(
        f"{COURSES_URL}/{course.id}/members",
        json={"email": "ada@school.example", "role": "Student"},
    )

    assert resp.status_code == 403


async def test_a_member_is_not_added_again(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)
    course = await add_course(db)

    first = await client.post(
        f"{COURSES_URL}/{course.id}/members",
        json={"email": "ada@school.example", "role": "Student"},
    )
    again = await client.post(
        f"{COURSES_URL}/{course.id}/members",
        json={"email": "ada@school.example", "role": "Staff"},
    )

    assert first.status_code == 201
    assert again.status_code == 409


async def test_adding_a_member_to_an_unknown_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)

    resp = await client.post(
        f"{COURSES_URL}/404/members",
        json={"email": "ada@school.example", "role": "Student"},
    )

    assert resp.status_code == 404


async def test_a_member_needs_an_address(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)
    course = await add_course(db)

    resp = await client.post(
        f"{COURSES_URL}/{course.id}/members",
        json={"email": "   ", "role": "Student"},
    )

    assert resp.status_code == 422


@pytest.mark.parametrize("role", [Role.admin, Role.staff, Role.student])
async def test_a_member_reads_themselves(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role
) -> None:
    user = await sign_in(client, db)
    course = await add_course(db)
    db.add(CourseMember(course_id=course.id, user_id=user.id, role=role))
    await db.commit()

    resp = await client.get(f"{COURSES_URL}/{course.id}/members/{user.id}")

    assert resp.status_code == 200
    assert resp.json()["user"]["id"] == user.id
    assert resp.json()["role"] == role.value


async def test_an_admin_reads_another_member(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    admin = await sign_in(client, db)
    course = await add_course(db)
    ada = await _add_member(db, course, Role.staff)
    db.add(CourseMember(course_id=course.id, user_id=admin.id, role=Role.admin))
    await db.commit()

    resp = await client.get(f"{COURSES_URL}/{course.id}/members/{ada.id}")

    assert resp.status_code == 200
    assert resp.json()["course_id"] == course.id
    assert resp.json()["user"]["email"] == "ada@school.example"
    assert resp.json()["role"] == "Staff"


@pytest.mark.parametrize("role", [Role.staff, Role.student, None])
async def test_only_an_admin_reads_another_member(
    client: httpx2.AsyncClient, db: AsyncSession, role: Role | None
) -> None:
    user = await sign_in(client, db)
    course = await add_course(db)
    ada = await _add_member(db, course, Role.student)
    if role is not None:
        db.add(CourseMember(course_id=course.id, user_id=user.id, role=role))
    await db.commit()

    resp = await client.get(f"{COURSES_URL}/{course.id}/members/{ada.id}")

    assert resp.status_code == 403


async def test_reading_a_user_who_is_not_a_member(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    await sign_in(client, db, is_superuser=True)
    course = await add_course(db)
    ada = User(email="ada@school.example")
    db.add(ada)
    await db.commit()

    resp = await client.get(f"{COURSES_URL}/{course.id}/members/{ada.id}")

    assert resp.status_code == 404


async def test_reading_a_member_of_an_unknown_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    user = await sign_in(client, db, is_superuser=True)

    resp = await client.get(f"{COURSES_URL}/404/members/{user.id}")

    assert resp.status_code == 404


async def _add_member(db: AsyncSession, course: Course, role: Role) -> User:
    """Add a user with a role in a course."""
    user = User(email="ada@school.example")
    db.add(user)
    await db.flush()
    db.add(CourseMember(course_id=course.id, user_id=user.id, role=role))
    await db.commit()
    return user
