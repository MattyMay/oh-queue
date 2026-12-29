import asyncio

import httpx2
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.entries import EntryStatus, Outcome
from app.core.roles import Role
from app.core.security import SESSION_COOKIE_NAME, create_session_token
from app.db.changes import QueueChanges
from app.models.course import Course, CourseMember
from app.models.entry import Entry
from app.models.user import User
from tests.build import open_queue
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


async def test_a_member_links_to_itself_and_its_course(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    user = await sign_in(client, db)
    await add_course(db, "Math 115")
    course = await add_course(db)
    db.add(
        CourseMember(course_id=course.id, user_id=user.id, role=Role.student)
    )
    await db.commit()

    resp = await client.get(f"{COURSES_URL}/{course.id}/members/{user.id}")

    assert resp.json()["links"] == {
        "self": {
            "href": f"{COURSES_URL}/{course.id}/members/{user.id}",
            "method": "GET",
        },
        "course": {"href": f"{COURSES_URL}/{course.id}", "method": "GET"},
        "change_role": None,
        "remove": None,
    }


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


@pytest.mark.parametrize("email", ["   ", "ada", "ada lovelace@school.example"])
async def test_a_member_needs_an_address(
    client: httpx2.AsyncClient, db: AsyncSession, email: str
) -> None:
    await sign_in(client, db, is_superuser=True)
    course = await add_course(db)

    resp = await client.post(
        f"{COURSES_URL}/{course.id}/members",
        json={"email": email, "role": "Student"},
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


async def test_an_admin_lists_the_members_by_role_and_address(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course, admin = await _administer(client, db)
    other = await add_course(db, "EECS 281")
    await _add_member(db, other, Role.staff, "elsewhere@school.example")
    await _add_member(db, course, Role.student, "zoe@school.example")
    await _add_member(db, course, Role.student, "bob@school.example")
    staff = await _add_member(db, course, Role.staff, "sam@school.example")

    resp = await client.get(f"{COURSES_URL}/{course.id}/members")

    assert resp.status_code == 200
    assert [
        (member["user"]["email"], member["role"])
        for member in resp.json()["data"]
    ] == [
        (admin.email, "Admin"),
        ("sam@school.example", "Staff"),
        ("bob@school.example", "Student"),
        ("zoe@school.example", "Student"),
    ]
    own, other_links = (m["links"] for m in resp.json()["data"][:2])
    assert (own["change_role"], own["remove"]) == (None, None)
    path = f"{COURSES_URL}/{course.id}/members/{staff.id}"
    assert other_links["change_role"] == {"href": path, "method": "PATCH"}
    assert other_links["remove"] == {"href": path, "method": "DELETE"}


async def test_an_admin_changes_a_role(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course, _admin = await _administer(client, db)
    ada = await _add_member(db, course, Role.student)
    bob = await _add_member(db, course, Role.student, "bob@school.example")

    resp = await client.patch(
        f"{COURSES_URL}/{course.id}/members/{ada.id}", json={"role": "Staff"}
    )

    assert resp.status_code == 200
    assert resp.json()["role"] == "Staff"
    roles = await _roles(db, course.id)
    assert (roles[ada.email], roles[bob.email]) == (Role.staff, Role.student)


async def test_an_admin_removes_a_member_and_their_entry_closes(
    client: httpx2.AsyncClient, db: AsyncSession, queue_changes: QueueChanges
) -> None:
    course, admin = await _administer(client, db)
    ada = await _add_member(db, course, Role.student)
    bob = await _add_member(db, course, Role.student, "bob@school.example")
    queue = open_queue(course.id)
    other_course = await add_course(db, "EECS 281")
    elsewhere = open_queue(other_course.id)
    db.add_all([queue, elsewhere])
    await db.flush()
    entry, kept, other = (
        Entry(queue_id=queue_id, student_id=student.id, description="Help")
        for queue_id, student in [
            (queue.id, ada),
            (queue.id, bob),
            (elsewhere.id, ada),
        ]
    )
    db.add_all([entry, kept, other])
    await db.commit()

    async with queue_changes.subscribe(queue.id) as signals:
        resp = await client.delete(
            f"{COURSES_URL}/{course.id}/members/{ada.id}"
        )
        await asyncio.wait_for(anext(signals), 2)

    assert resp.status_code == 204
    assert (await _roles(db, course.id)).keys() == {admin.email, bob.email}
    for row in (entry, kept, other):
        await db.refresh(row)
    assert entry.status is EntryStatus.closed
    assert entry.outcome is Outcome.removed
    assert kept.status is EntryStatus.waiting
    assert other.status is EntryStatus.waiting
    events = await client.get(f"/api/v1/entries/{entry.id}/events")
    [closed] = events.json()["data"]
    assert (closed["kind"], closed["outcome"]) == ("closed", "removed")
    assert closed["actor"]["id"] == admin.id


async def test_an_admin_does_not_change_or_remove_themselves(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course, admin = await _administer(client, db)
    course_id = course.id
    path = f"{COURSES_URL}/{course_id}/members/{admin.id}"

    changed = await client.patch(path, json={"role": "Student"})
    removed = await client.delete(path)

    assert (changed.status_code, removed.status_code) == (403, 403)
    assert await _roles(db, course_id) == {"tester@school.example": Role.admin}


async def test_changing_and_removing_a_user_who_is_not_a_member(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course, _admin = await _administer(client, db)
    path = f"{COURSES_URL}/{course.id}/members/404"

    changed = await client.patch(path, json={"role": "Student"})
    removed = await client.delete(path)

    assert (changed.status_code, removed.status_code) == (404, 404)


async def test_an_admin_gives_many_addresses_a_staff_role(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course, admin = await _administer(client, db)
    ada = await _add_member(db, course, Role.student)
    sam = await _add_member(db, course, Role.staff, "sam@school.example")
    bob = await _add_member(db, course, Role.student, "bob@school.example")

    resp = await client.post(
        f"{COURSES_URL}/{course.id}/staff",
        json={
            "emails": [
                "New@school.example",
                "new@school.example",
                ada.email,
                sam.email,
                admin.email,
            ],
            "role": "Staff",
        },
    )

    assert resp.status_code == 200
    assert resp.json() == {
        "added": ["new@school.example"],
        "raised": ["ada@school.example"],
        "unchanged": ["sam@school.example", "tester@school.example"],
    }
    assert await _roles(db, course.id) == {
        "new@school.example": Role.staff,
        ada.email: Role.staff,
        sam.email: Role.staff,
        admin.email: Role.admin,
        bob.email: Role.student,
    }


async def test_a_bulk_add_does_not_make_students(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course, _admin = await _administer(client, db)

    resp = await client.post(
        f"{COURSES_URL}/{course.id}/staff",
        json={"emails": ["ada@school.example"], "role": "Student"},
    )

    assert resp.status_code == 422


async def test_a_roster_replaces_the_students_and_keeps_the_staff(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course, admin = await _administer(client, db)
    kept = await _add_member(db, course, Role.student)
    gone = await _add_member(db, course, Role.student, "bob@school.example")
    sam = await _add_member(db, course, Role.staff, "sam@school.example")
    other_course = await add_course(db, "EECS 281")
    db.add(
        CourseMember(
            course_id=other_course.id, user_id=gone.id, role=Role.student
        )
    )
    await db.commit()
    roster = {
        "emails": [
            " ADA@school.example ",
            "ada@school.example",
            "New@school.example",
            sam.email,
        ]
    }
    before = await _roles(db, course.id)

    preview = await client.post(
        f"{COURSES_URL}/{course.id}/roster/preview", json=roster
    )

    assert preview.status_code == 200
    assert preview.json()["added"] == ["new@school.example"]
    assert [u["id"] for u in preview.json()["removed"]] == [gone.id]
    assert preview.json()["kept"] == 1
    assert preview.json()["staff"] == [sam.email]
    assert await _roles(db, course.id) == before
    users = select(func.count()).select_from(User)
    assert await db.scalar(users) == 4

    applied = await client.put(f"{COURSES_URL}/{course.id}/roster", json=roster)

    assert applied.status_code == 200
    assert applied.json() == preview.json()
    assert await _roles(db, course.id) == {
        admin.email: Role.admin,
        sam.email: Role.staff,
        kept.email: Role.student,
        "new@school.example": Role.student,
    }
    assert await _roles(db, other_course.id) == {gone.email: Role.student}


async def test_a_roster_closes_the_entries_of_the_students_it_removes(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    course, _admin = await _administer(client, db)
    ada = await _add_member(db, course, Role.student)
    bob = await _add_member(db, course, Role.student, "bob@school.example")
    queue = open_queue(course.id)
    db.add(queue)
    await db.flush()
    stays, closes = (
        Entry(queue_id=queue.id, student_id=user.id, description="Help")
        for user in (ada, bob)
    )
    db.add_all([stays, closes])
    await db.commit()

    await client.put(
        f"{COURSES_URL}/{course.id}/roster", json={"emails": [ada.email]}
    )

    await db.refresh(stays)
    await db.refresh(closes)
    assert stays.status is EntryStatus.waiting
    assert closes.outcome is Outcome.removed


@pytest.mark.parametrize("emails", [[], ["ada@school.example", "Ada"]])
async def test_a_roster_needs_addresses(
    client: httpx2.AsyncClient, db: AsyncSession, emails: list[str]
) -> None:
    course, _admin = await _administer(client, db)
    ada = await _add_member(db, course, Role.student, "bob@school.example")

    resp = await client.put(
        f"{COURSES_URL}/{course.id}/roster", json={"emails": emails}
    )

    assert resp.status_code == 422
    assert ada.email in await _roles(db, course.id)


ADMIN_REQUESTS: list[tuple[str, str, object]] = [
    ("GET", "/members", None),
    ("PATCH", "/members/{ada}", {"role": "Staff"}),
    ("DELETE", "/members/{ada}", None),
    ("POST", "/staff", {"emails": ["x@school.example"], "role": "Staff"}),
    ("POST", "/roster/preview", {"emails": ["x@school.example"]}),
    ("PUT", "/roster", {"emails": ["x@school.example"]}),
]


@pytest.mark.parametrize(("method", "path", "body"), ADMIN_REQUESTS)
@pytest.mark.parametrize("role", [Role.staff, Role.student, None])
async def test_only_an_admin_manages_members(  # noqa: PLR0913, PLR0917
    client: httpx2.AsyncClient,
    db: AsyncSession,
    role: Role | None,
    method: str,
    path: str,
    body: object,
) -> None:
    user = await sign_in(client, db)
    course = await add_course(db)
    course_id = course.id
    ada = await _add_member(db, course, Role.student)
    if role is not None:
        db.add(CourseMember(course_id=course.id, user_id=user.id, role=role))
        await db.commit()
    before = await _roles(db, course_id)

    resp = await client.request(
        method,
        f"{COURSES_URL}/{course_id}{path.format(ada=ada.id)}",
        json=body,
    )

    assert resp.status_code == 403
    assert await _roles(db, course_id) == before


@pytest.mark.parametrize(("method", "path", "body"), ADMIN_REQUESTS)
async def test_managing_the_members_of_an_unknown_course(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    method: str,
    path: str,
    body: object,
) -> None:
    await sign_in(client, db, is_superuser=True)

    resp = await client.request(
        method, f"{COURSES_URL}/404{path.format(ada=1)}", json=body
    )

    assert resp.status_code == 404


async def _administer(
    client: httpx2.AsyncClient, db: AsyncSession
) -> tuple[Course, User]:
    """Add a course, and sign in as an admin of it."""
    admin = await sign_in(client, db)
    course = await add_course(db)
    db.add(CourseMember(course_id=course.id, user_id=admin.id, role=Role.admin))
    await db.commit()
    return course, admin


async def _roles(db: AsyncSession, course_id: int) -> dict[str, Role]:
    """Return the role of each member of a course, by address."""
    rows = await db.execute(
        select(User.email, CourseMember.role)
        .join(CourseMember.user)
        .where(CourseMember.course_id == course_id)
    )
    return dict(rows.tuples().all())


async def _add_member(
    db: AsyncSession,
    course: Course,
    role: Role,
    email: str = "ada@school.example",
) -> User:
    """Add a user with a role in a course."""
    user = User(email=email)
    db.add(user)
    await db.flush()
    db.add(CourseMember(course_id=course.id, user_id=user.id, role=role))
    await db.commit()
    return user
