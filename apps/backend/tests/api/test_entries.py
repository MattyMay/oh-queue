import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx2
import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.entries import FieldSetting
from app.core.roles import Role
from app.core.security import SESSION_COOKIE_NAME, create_session_token
from app.db.changes import QueueChanges
from app.models.course import Course, CourseMember
from app.models.entry import Entry
from app.models.queue import Queue
from app.models.user import User
from tests.build import open_queue
from tests.conftest import TEST_SETTINGS
from tests.links import without_links


@dataclass(frozen=True)
class Setup:
    """A queue in a course, with members in each role.

    Attributes:
        queue_id: The queue.
        alice: A student.
        bob: A student.
        staff: A staff member.
        other_staff: A staff member.
        admin: An admin.
    """

    queue_id: int
    alice: User
    bob: User
    staff: User
    other_staff: User
    admin: User


@pytest.fixture
async def setup(db: AsyncSession) -> Setup:
    """Add a queue in a course, with members in each role."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    queue = open_queue(course.id)
    db.add(queue)
    users = {
        name: User(email=f"{name}@school.example", first_name=name)
        for name in ["alice", "bob", "staff", "other_staff", "admin"]
    }
    db.add_all(users.values())
    await db.flush()
    roles = {
        "alice": Role.student,
        "bob": Role.student,
        "staff": Role.staff,
        "other_staff": Role.staff,
        "admin": Role.admin,
    }
    db.add_all(
        CourseMember(course_id=course.id, user_id=users[name].id, role=role)
        for name, role in roles.items()
    )
    await db.commit()
    return Setup(queue_id=queue.id, **users)


async def test_a_student_joins_a_queue(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    _sign_in(client, setup.alice)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries",
        json={"description": "  Segfault in P2  "},
    )

    assert resp.status_code == 201
    body = resp.json()
    assert body["queue_id"] == setup.queue_id
    assert body["student"]["id"] == setup.alice.id
    assert body["description"] == "Segfault in P2"
    assert body["status"] == "waiting"
    assert body["pinned"] is False
    assert resp.headers["location"] == f"/api/v1/entries/{body['id']}"


async def test_a_student_does_not_join_a_queue_twice(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    await _join(client, setup, setup.alice)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries",
        json={"description": "Again"},
    )

    assert resp.status_code == 409


async def test_a_student_does_not_join_a_closed_queue(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    await _close_queue(client, setup)
    _sign_in(client, setup.alice)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries", json={"description": "A"}
    )

    assert resp.status_code == 409


async def test_an_entry_keeps_its_place_and_gets_help_after_its_queue_closes(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)

    await _close_queue(client, setup)

    _sign_in(client, setup.alice)
    read = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")
    assert read.json()["position"] == 1
    _sign_in(client, setup.staff)
    helped = await client.post(f"/api/v1/entries/{entry_id}/help")
    assert helped.status_code == 200


async def test_a_student_joins_again_after_their_entry_closes(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    await _leave(client, entry_id)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries",
        json={"description": "Again"},
    )

    assert resp.status_code == 201


async def test_a_student_joins_again_and_again(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    for _ in range(10):
        entry_id = await _join(client, setup, setup.alice)
        await _leave(client, entry_id)


@pytest.mark.parametrize("who", ["staff", "admin"])
async def test_staff_do_not_join_a_queue(
    client: httpx2.AsyncClient, setup: Setup, who: str
) -> None:
    _sign_in(client, getattr(setup, who))

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries",
        json={"description": "Help"},
    )

    assert resp.status_code == 403


async def test_a_non_member_does_not_join_a_queue(
    client: httpx2.AsyncClient, db: AsyncSession, setup: Setup
) -> None:
    stranger = User(email="stranger@school.example")
    db.add(stranger)
    await db.commit()
    _sign_in(client, stranger)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries",
        json={"description": "Help"},
    )

    assert resp.status_code == 403


async def test_joining_an_unknown_queue(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    _sign_in(client, setup.alice)

    resp = await client.post(
        "/api/v1/queues/404/entries", json={"description": "Help"}
    )

    assert resp.status_code == 404


@pytest.mark.parametrize(
    ("description", "code"), [("   ", 422), ("x" * 500, 201), ("x" * 501, 422)]
)
async def test_a_description_has_1_to_500_characters(
    client: httpx2.AsyncClient, setup: Setup, description: str, code: int
) -> None:
    _sign_in(client, setup.alice)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries",
        json={"description": description},
    )

    assert resp.status_code == code


FIELDS = {
    "description": "Segfault in P2",
    "location": "Table 4",
    "meeting_link": "https://meet.example/ada",
}
"""A value for each field of an entry."""


async def test_an_entry_holds_each_field_the_student_gives(
    client: httpx2.AsyncClient, db: AsyncSession, setup: Setup
) -> None:
    await _set_fields(db, setup, **dict.fromkeys(FIELDS, FieldSetting.optional))
    _sign_in(client, setup.alice)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries", json=FIELDS
    )

    assert resp.status_code == 201
    assert {field: resp.json()[field] for field in FIELDS} == FIELDS


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize(
    "case",
    [
        (FieldSetting.required, True, 201),
        (FieldSetting.required, False, 409),
        (FieldSetting.optional, True, 201),
        (FieldSetting.optional, False, 201),
        (FieldSetting.off, True, 409),
        (FieldSetting.off, False, 201),
    ],
)
async def test_joining_follows_the_setting_of_each_field(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    setup: Setup,
    field: str,
    case: tuple[FieldSetting, bool, int],
) -> None:
    setting, given, code = case
    await _set_fields(db, setup, **{field: setting})
    _sign_in(client, setup.alice)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries",
        json={field: FIELDS[field]} if given else {},
    )

    assert resp.status_code == code


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize(
    "case",
    [
        (FieldSetting.required, True, 200),
        (FieldSetting.required, False, 409),
        (FieldSetting.optional, True, 200),
        (FieldSetting.optional, False, 200),
        (FieldSetting.off, True, 409),
        (FieldSetting.off, False, 200),
    ],
)
async def test_editing_follows_the_setting_of_each_field(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    setup: Setup,
    field: str,
    case: tuple[FieldSetting, bool, int],
) -> None:
    setting, given, code = case
    entry_id = await _join(client, setup, setup.alice)
    await _set_fields(db, setup, **{field: setting})

    resp = await client.patch(
        f"/api/v1/entries/{entry_id}",
        json=_values(**{field: FIELDS[field]} if given else {}),
    )

    assert resp.status_code == code


async def test_an_edit_clears_an_optional_field(
    client: httpx2.AsyncClient, db: AsyncSession, setup: Setup
) -> None:
    await _set_fields(db, setup, location=FieldSetting.optional)
    _sign_in(client, setup.alice)
    joined = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries", json={"location": "Table 4"}
    )

    resp = await client.patch(
        f"/api/v1/entries/{joined.json()['id']}", json=_values()
    )

    assert resp.json()["location"] is None


async def test_an_edit_keeps_the_value_of_a_field_that_is_now_off(
    client: httpx2.AsyncClient, db: AsyncSession, setup: Setup
) -> None:
    await _set_fields(db, setup, location=FieldSetting.required)
    _sign_in(client, setup.alice)
    joined = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries", json={"location": "Table 4"}
    )
    await _set_fields(db, setup, description=FieldSetting.required)

    resp = await client.patch(
        f"/api/v1/entries/{joined.json()['id']}",
        json=_values(description="Segfault"),
    )

    assert resp.json()["description"] == "Segfault"
    assert resp.json()["location"] == "Table 4"


async def test_an_edit_that_leaves_out_a_field_is_refused(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)

    resp = await client.patch(
        f"/api/v1/entries/{entry_id}", json={"description": "Changed"}
    )

    assert resp.status_code == 422


@pytest.mark.parametrize(
    ("location", "code"), [("   ", 422), ("x" * 200, 201), ("x" * 201, 422)]
)
async def test_a_location_has_1_to_200_characters(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    setup: Setup,
    location: str,
    code: int,
) -> None:
    await _set_fields(db, setup, location=FieldSetting.required)
    _sign_in(client, setup.alice)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries", json={"location": location}
    )

    assert resp.status_code == code


LONGEST_LINK = "https://meet.example/".ljust(2000, "x")


@pytest.mark.parametrize(
    ("link", "code"),
    [
        ("https://meet.example/ada", 201),
        ("http://meet.example", 201),
        (LONGEST_LINK, 201),
        (LONGEST_LINK + "x", 422),
        ("", 422),
        ("meet.example/ada", 422),
        ("https://", 422),
        ("https://exa mple.com/ada", 422),
        ("https://meet.example:99999999/", 422),
        ("ftp://meet.example/ada", 422),
        ("javascript:alert(1)", 422),
        ("data:text/html,hello", 422),
    ],
)
async def test_a_meeting_link_is_a_web_address(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    setup: Setup,
    link: str,
    code: int,
) -> None:
    await _set_fields(db, setup, meeting_link=FieldSetting.required)
    _sign_in(client, setup.alice)

    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries", json={"meeting_link": link}
    )

    assert resp.status_code == code


async def test_staff_read_the_open_entries_in_queue_order(
    client: httpx2.AsyncClient, db: AsyncSession, setup: Setup
) -> None:
    carol = await _add_student(db, setup, "carol")
    dave = await _add_student(db, setup, "dave")
    first = await _join(client, setup, setup.alice)
    closed = await _join(client, setup, setup.bob)
    earlier = await _join(client, setup, carol)
    later = await _join(client, setup, dave)
    _sign_in(client, setup.staff)
    await _close(client, closed, "helped")
    await db.execute(update(Entry).where(Entry.id == later).values(priority=1))
    await db.commit()
    await client.put(f"/api/v1/entries/{earlier}/pin")

    resp = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")

    assert resp.status_code == 200
    assert resp.json()["role"] == "Staff"
    assert [e["id"] for e in resp.json()["data"]] == [earlier, later, first]


async def test_a_student_reads_their_place_in_the_queue(
    client: httpx2.AsyncClient, db: AsyncSession, setup: Setup
) -> None:
    carol = await _add_student(db, setup, "carol")
    helped = await _join(client, setup, setup.bob)
    await _join(client, setup, carol)
    own = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await client.post(f"/api/v1/entries/{helped}/help")
    _sign_in(client, setup.alice)

    resp = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")

    assert resp.status_code == 200
    body = resp.json()
    assert body["role"] == "Student"
    assert body["waiting"] == 2
    assert body["entry"]["id"] == own
    assert body["position"] == 2
    assert "data" not in body


async def test_a_student_reads_how_many_entries_are_being_helped(
    client: httpx2.AsyncClient, db: AsyncSession, setup: Setup
) -> None:
    carol = await _add_student(db, setup, "carol")
    first = await _join(client, setup, setup.bob)
    second = await _join(client, setup, carol)
    await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    for entry_id in (first, second):
        await client.post(f"/api/v1/entries/{entry_id}/help")
    _sign_in(client, setup.alice)

    resp = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")

    assert resp.json()["being_helped"] == 2


async def test_a_student_without_an_entry_reads_only_the_counts(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    await _join(client, setup, setup.bob)
    _sign_in(client, setup.alice)

    resp = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")

    assert without_links(resp.json()) == {
        "role": "Student",
        "waiting": 1,
        "being_helped": 0,
        "entry": None,
        "position": None,
    }


async def test_a_student_being_helped_has_no_place(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await client.post(f"/api/v1/entries/{entry_id}/help")
    _sign_in(client, setup.alice)

    resp = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")

    body = resp.json()
    assert body["entry"]["helper"]["id"] == setup.staff.id
    assert body["position"] is None


async def test_a_non_member_does_not_read_the_entries(
    client: httpx2.AsyncClient, db: AsyncSession, setup: Setup
) -> None:
    stranger = User(email="stranger@school.example")
    db.add(stranger)
    await db.commit()
    _sign_in(client, stranger)

    resp = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")

    assert resp.status_code == 403


async def test_a_student_reads_their_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)

    resp = await client.get(f"/api/v1/entries/{entry_id}")

    assert resp.status_code == 200
    assert resp.json()["id"] == entry_id
    assert resp.json()["student"]["id"] == setup.alice.id


@pytest.mark.parametrize("who", ["staff", "admin"])
async def test_staff_read_an_entry(
    client: httpx2.AsyncClient, setup: Setup, who: str
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, getattr(setup, who))

    resp = await client.get(f"/api/v1/entries/{entry_id}")

    assert resp.status_code == 200
    assert resp.json()["id"] == entry_id


async def test_a_student_does_not_read_another_students_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.bob)

    resp = await client.get(f"/api/v1/entries/{entry_id}")

    assert resp.status_code == 403


async def test_reading_an_unknown_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    _sign_in(client, setup.staff)

    resp = await client.get("/api/v1/entries/404")

    assert resp.status_code == 404


@pytest.mark.parametrize(
    ("who", "state", "expected"),
    [
        ("alice", "waiting", {"edit": "PATCH ", "leave": "POST /leave"}),
        ("alice", "being_helped", {"leave": "POST /leave"}),
        ("alice", "closed", {}),
        (
            "staff",
            "waiting",
            {
                "read_events": "GET /events",
                "start_help": "POST /help",
                "close": "POST /close",
                "pin": "PUT /pin",
            },
        ),
        (
            "admin",
            "pinned",
            {
                "read_events": "GET /events",
                "start_help": "POST /help",
                "close": "POST /close",
                "unpin": "DELETE /pin",
            },
        ),
        (
            "staff",
            "being_helped",
            {
                "read_events": "GET /events",
                "stop_help": "DELETE /help",
                "hand_off": "POST /hand-off",
                "close": "POST /close",
                "pin": "PUT /pin",
            },
        ),
        ("staff", "closed", {"read_events": "GET /events"}),
    ],
)
async def test_an_entry_links_to_what_the_reader_may_do_now(
    client: httpx2.AsyncClient,
    setup: Setup,
    who: str,
    state: str,
    expected: dict[str, str],
) -> None:
    await _join(client, setup, setup.bob)
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    if state == "pinned":
        await client.put(f"/api/v1/entries/{entry_id}/pin")
    if state == "being_helped":
        await client.post(f"/api/v1/entries/{entry_id}/help")
    if state == "closed":
        await _close(client, entry_id, "helped")
    _sign_in(client, getattr(setup, who))

    resp = await client.get(f"/api/v1/entries/{entry_id}")

    here = f"/api/v1/entries/{entry_id}"
    links = {
        "self": {"href": here, "method": "GET"},
        "queue": {"href": f"/api/v1/queues/{setup.queue_id}", "method": "GET"},
    }
    for name, request in expected.items():
        method, suffix = request.split(" ")
        links[name] = {"href": here + suffix, "method": method}
    assert {k: v for k, v in resp.json()["links"].items() if v} == links


async def test_an_action_answers_with_the_links_of_the_new_state(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)

    resp = await client.post(f"/api/v1/entries/{entry_id}/help")

    links = resp.json()["links"]
    assert links["start_help"] is None
    assert links["stop_help"] is not None


async def test_staff_read_the_links_of_each_open_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    alice = await _join(client, setup, setup.alice)
    bob = await _join(client, setup, setup.bob)
    _sign_in(client, setup.staff)

    resp = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")

    links = [entry["links"] for entry in resp.json()["data"]]
    assert [link["self"]["href"] for link in links] == [
        f"/api/v1/entries/{alice}",
        f"/api/v1/entries/{bob}",
    ]
    assert all(link["start_help"] is not None for link in links)


async def test_a_student_reads_the_links_of_their_own_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    await _join(client, setup, setup.alice)

    resp = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")

    links = resp.json()["entry"]["links"]
    assert links["edit"] is not None
    assert links["start_help"] is None


@pytest.mark.parametrize("who", ["alice", "staff"])
async def test_the_open_entries_link_to_themselves_and_their_queue(
    client: httpx2.AsyncClient, setup: Setup, who: str
) -> None:
    _sign_in(client, getattr(setup, who))

    resp = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")

    queue = f"/api/v1/queues/{setup.queue_id}"
    assert resp.json()["links"] == {
        "self": {"href": f"{queue}/entries", "method": "GET"},
        "queue": {"href": queue, "method": "GET"},
    }


async def test_the_changes_to_an_entry_link_to_it(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    await _join(client, setup, setup.bob)
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)

    resp = await client.get(f"/api/v1/entries/{entry_id}/events")

    entry = f"/api/v1/entries/{entry_id}"
    assert resp.json()["links"] == {
        "self": {"href": f"{entry}/events", "method": "GET"},
        "entry": {"href": entry, "method": "GET"},
    }


async def test_a_student_edits_their_waiting_entry_and_keeps_their_place(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    own = await _join(client, setup, setup.alice)
    await _join(client, setup, setup.bob)
    _sign_in(client, setup.alice)

    resp = await client.patch(
        f"/api/v1/entries/{own}", json=_values(description="Now a linker error")
    )

    assert resp.status_code == 200
    assert resp.json()["description"] == "Now a linker error"
    _sign_in(client, setup.staff)
    listed = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")
    assert listed.json()["data"][0]["id"] == own


@pytest.mark.parametrize("who", ["bob", "staff"])
async def test_only_the_student_edits_an_entry(
    client: httpx2.AsyncClient, setup: Setup, who: str
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, getattr(setup, who))

    resp = await client.patch(
        f"/api/v1/entries/{entry_id}", json=_values(description="Changed")
    )

    assert resp.status_code == 403


async def test_a_student_does_not_edit_an_entry_being_helped(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await client.post(f"/api/v1/entries/{entry_id}/help")
    _sign_in(client, setup.alice)

    resp = await client.patch(
        f"/api/v1/entries/{entry_id}", json=_values(description="Changed")
    )

    assert resp.status_code == 409


async def test_editing_an_unknown_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    _sign_in(client, setup.alice)

    resp = await client.patch(
        "/api/v1/entries/404", json=_values(description="Changed")
    )

    assert resp.status_code == 404


@pytest.mark.parametrize("who", ["staff", "admin"])
async def test_staff_start_to_help_a_waiting_entry(
    client: httpx2.AsyncClient, setup: Setup, who: str
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    helper = getattr(setup, who)
    _sign_in(client, helper)

    resp = await client.post(f"/api/v1/entries/{entry_id}/help")

    assert resp.status_code == 200
    assert resp.json()["status"] == "being_helped"
    assert resp.json()["helper"]["id"] == helper.id


async def test_staff_do_not_help_an_entry_another_staff_member_helps(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await client.post(f"/api/v1/entries/{entry_id}/help")
    _sign_in(client, setup.other_staff)

    resp = await client.post(f"/api/v1/entries/{entry_id}/help")

    assert resp.status_code == 409


async def test_a_student_does_not_start_help(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)

    resp = await client.post(f"/api/v1/entries/{entry_id}/help")

    assert resp.status_code == 403


async def test_staff_put_an_entry_back_to_waiting_in_its_place(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    first = await _join(client, setup, setup.alice)
    await _join(client, setup, setup.bob)
    _sign_in(client, setup.staff)
    await client.post(f"/api/v1/entries/{first}/help")

    resp = await client.delete(f"/api/v1/entries/{first}/help")

    assert resp.status_code == 200
    assert resp.json()["status"] == "waiting"
    assert resp.json()["helper"] is None
    _sign_in(client, setup.alice)
    listed = await client.get(f"/api/v1/queues/{setup.queue_id}/entries")
    assert listed.json()["position"] == 1


async def test_staff_do_not_stop_help_on_a_waiting_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)

    resp = await client.delete(f"/api/v1/entries/{entry_id}/help")

    assert resp.status_code == 409


async def test_a_student_does_not_stop_help(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await client.post(f"/api/v1/entries/{entry_id}/help")
    _sign_in(client, setup.alice)

    resp = await client.delete(f"/api/v1/entries/{entry_id}/help")

    assert resp.status_code == 403


@pytest.mark.parametrize("to", ["other_staff", "admin"])
async def test_staff_hand_off_an_entry(
    client: httpx2.AsyncClient, setup: Setup, to: str
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await client.post(f"/api/v1/entries/{entry_id}/help")
    helper = getattr(setup, to)

    resp = await client.post(
        f"/api/v1/entries/{entry_id}/hand-off", json={"helper_id": helper.id}
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == "being_helped"
    assert resp.json()["helper"]["id"] == helper.id


async def test_staff_do_not_hand_off_to_a_student_or_an_unknown_user(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await client.post(f"/api/v1/entries/{entry_id}/help")

    to_student = await client.post(
        f"/api/v1/entries/{entry_id}/hand-off",
        json={"helper_id": setup.bob.id},
    )
    to_unknown = await client.post(
        f"/api/v1/entries/{entry_id}/hand-off", json={"helper_id": 404}
    )

    assert to_student.status_code == 404
    assert to_unknown.status_code == 404


async def test_staff_do_not_hand_off_a_waiting_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)

    resp = await client.post(
        f"/api/v1/entries/{entry_id}/hand-off",
        json={"helper_id": setup.other_staff.id},
    )

    assert resp.status_code == 409


async def test_a_student_does_not_hand_off(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await client.post(f"/api/v1/entries/{entry_id}/help")
    _sign_in(client, setup.alice)

    resp = await client.post(
        f"/api/v1/entries/{entry_id}/hand-off",
        json={"helper_id": setup.other_staff.id},
    )

    assert resp.status_code == 403


@pytest.mark.parametrize(
    ("outcome", "helping"),
    [("helped", True), ("not_found", False), ("removed", False)],
)
async def test_staff_close_an_open_entry(
    client: httpx2.AsyncClient, setup: Setup, outcome: str, *, helping: bool
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    if helping:
        await client.post(f"/api/v1/entries/{entry_id}/help")

    resp = await client.post(
        f"/api/v1/entries/{entry_id}/close", json={"outcome": outcome}
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == "closed"
    assert resp.json()["outcome"] == outcome


@pytest.mark.parametrize("helping", [False, True])
async def test_a_student_leaves_while_open(
    client: httpx2.AsyncClient, setup: Setup, *, helping: bool
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    if helping:
        _sign_in(client, setup.staff)
        await client.post(f"/api/v1/entries/{entry_id}/help")
        _sign_in(client, setup.alice)

    resp = await client.post(f"/api/v1/entries/{entry_id}/leave")

    assert resp.status_code == 200
    assert resp.json()["status"] == "closed"
    assert resp.json()["outcome"] == "left"


@pytest.mark.parametrize("who", ["staff", "bob"])
async def test_only_the_entrys_student_leaves(
    client: httpx2.AsyncClient, setup: Setup, who: str
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, getattr(setup, who))

    resp = await client.post(f"/api/v1/entries/{entry_id}/leave")

    assert resp.status_code == 403


async def test_a_closed_entry_is_not_left(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    await _leave(client, entry_id)

    resp = await client.post(f"/api/v1/entries/{entry_id}/leave")

    assert resp.status_code == 409


async def test_a_student_does_not_close_their_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)

    resp = await client.post(
        f"/api/v1/entries/{entry_id}/close", json={"outcome": "helped"}
    )

    assert resp.status_code == 403


async def test_staff_do_not_close_an_entry_as_left(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)

    resp = await client.post(
        f"/api/v1/entries/{entry_id}/close", json={"outcome": "left"}
    )

    assert resp.status_code == 422


async def test_a_closed_entry_does_not_close_again(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await _close(client, entry_id, "helped")

    resp = await client.post(
        f"/api/v1/entries/{entry_id}/close", json={"outcome": "removed"}
    )

    assert resp.status_code == 409


async def test_staff_pin_and_unpin_an_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)

    pinned = await client.put(f"/api/v1/entries/{entry_id}/pin")
    unpinned = await client.delete(f"/api/v1/entries/{entry_id}/pin")

    assert pinned.status_code == 200
    assert pinned.json()["pinned"] is True
    assert unpinned.status_code == 200
    assert unpinned.json()["pinned"] is False


async def test_pinning_twice_or_unpinning_an_unpinned_entry_changes_nothing(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)

    unpin = await client.delete(f"/api/v1/entries/{entry_id}/pin")
    await client.put(f"/api/v1/entries/{entry_id}/pin")
    pin_again = await client.put(f"/api/v1/entries/{entry_id}/pin")

    assert unpin.status_code == 200
    assert unpin.json()["pinned"] is False
    assert pin_again.status_code == 200
    assert pin_again.json()["pinned"] is True
    events = await client.get(f"/api/v1/entries/{entry_id}/events")
    kinds = [event["kind"] for event in events.json()["data"]]
    assert kinds == ["joined", "pinned"]


async def test_staff_do_not_pin_a_closed_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    _sign_in(client, setup.staff)
    await _close(client, entry_id, "helped")

    resp = await client.put(f"/api/v1/entries/{entry_id}/pin")

    assert resp.status_code == 409


async def test_a_student_does_not_pin(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)

    resp = await client.put(f"/api/v1/entries/{entry_id}/pin")

    assert resp.status_code == 403


async def test_staff_read_each_change_to_an_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)
    await client.patch(
        f"/api/v1/entries/{entry_id}", json=_values(description="Changed")
    )
    _sign_in(client, setup.staff)
    await client.put(f"/api/v1/entries/{entry_id}/pin")
    await client.delete(f"/api/v1/entries/{entry_id}/pin")
    await client.post(f"/api/v1/entries/{entry_id}/help")
    await client.delete(f"/api/v1/entries/{entry_id}/help")
    await client.post(f"/api/v1/entries/{entry_id}/help")
    await client.post(
        f"/api/v1/entries/{entry_id}/hand-off",
        json={"helper_id": setup.other_staff.id},
    )
    _sign_in(client, setup.other_staff)
    await _close(client, entry_id, "helped")

    resp = await client.get(f"/api/v1/entries/{entry_id}/events")

    assert resp.status_code == 200
    assert [_summary(event) for event in resp.json()["data"]] == [
        ("joined", setup.alice.id, None, None),
        ("edited", setup.alice.id, None, None),
        ("pinned", setup.staff.id, None, None),
        ("unpinned", setup.staff.id, None, None),
        ("help_started", setup.staff.id, setup.staff.id, None),
        ("help_stopped", setup.staff.id, None, None),
        ("help_started", setup.staff.id, setup.staff.id, None),
        ("handed_off", setup.staff.id, setup.other_staff.id, None),
        ("closed", setup.other_staff.id, None, "helped"),
    ]


async def test_a_student_does_not_read_the_changes_to_their_entry(
    client: httpx2.AsyncClient, setup: Setup
) -> None:
    entry_id = await _join(client, setup, setup.alice)

    resp = await client.get(f"/api/v1/entries/{entry_id}/events")

    assert resp.status_code == 403


async def test_each_change_to_an_entry_signals_its_queue(
    client: httpx2.AsyncClient, setup: Setup, queue_changes: QueueChanges
) -> None:
    async with queue_changes.subscribe(setup.queue_id) as signals:
        entry_id = await _join(client, setup, setup.alice)
        await _next(signals)
        changes = [
            ("PATCH", "", _values(description="Changed")),
            ("PUT", "/pin", None),
            ("DELETE", "/pin", None),
            ("POST", "/help", None),
            ("DELETE", "/help", None),
            ("POST", "/help", None),
            ("POST", "/hand-off", {"helper_id": setup.other_staff.id}),
            ("POST", "/close", {"outcome": "helped"}),
        ]
        for method, path, body in changes:
            _sign_in(client, setup.alice if method == "PATCH" else setup.staff)

            resp = await client.request(
                method, f"/api/v1/entries/{entry_id}{path}", json=body
            )

            assert resp.status_code == 200
            await _next(signals)


async def test_leaving_signals_the_queue(
    client: httpx2.AsyncClient, setup: Setup, queue_changes: QueueChanges
) -> None:
    async with queue_changes.subscribe(setup.queue_id) as signals:
        entry_id = await _join(client, setup, setup.alice)
        await _next(signals)

        await _leave(client, entry_id)

        await _next(signals)


async def _set_fields(
    db: AsyncSession, setup: Setup, **settings: FieldSetting
) -> None:
    """Set the named fields of the queue, and turn every other field off."""
    await db.execute(
        update(Queue)
        .where(Queue.id == setup.queue_id)
        .values(
            {
                f"{field}_setting": settings.get(field, FieldSetting.off)
                for field in FIELDS
            }
        )
    )
    await db.commit()


def _values(**given: str) -> dict[str, str | None]:
    """Return the body of an edit, with null for each field not given."""
    return {**dict.fromkeys(FIELDS), **given}


def _sign_in(client: httpx2.AsyncClient, user: User) -> None:
    """Make the client's next requests as a user."""
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )


async def _join(client: httpx2.AsyncClient, setup: Setup, user: User) -> int:
    """Sign in as a student, and join the queue. Return the entry's id."""
    _sign_in(client, user)
    resp = await client.post(
        f"/api/v1/queues/{setup.queue_id}/entries",
        json={"description": "Help"},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


async def _leave(client: httpx2.AsyncClient, entry_id: int) -> None:
    """Leave the queue as the signed-in student."""
    resp = await client.post(f"/api/v1/entries/{entry_id}/leave")
    assert resp.status_code == 200


async def _close(
    client: httpx2.AsyncClient, entry_id: int, outcome: str
) -> None:
    """Close an entry as the signed-in user."""
    resp = await client.post(
        f"/api/v1/entries/{entry_id}/close", json={"outcome": outcome}
    )
    assert resp.status_code == 200


async def _add_student(db: AsyncSession, setup: Setup, name: str) -> User:
    """Add a student to the course of the queue."""
    queue = await db.get_one(Queue, setup.queue_id)
    user = User(email=f"{name}@school.example")
    db.add(user)
    await db.flush()
    db.add(
        CourseMember(
            course_id=queue.course_id, user_id=user.id, role=Role.student
        )
    )
    await db.commit()
    return user


def _summary(event: dict[str, Any]) -> tuple[Any, ...]:
    """Return an event's kind, actor id, helper id, and outcome."""
    return (
        event["kind"],
        event["actor"] and event["actor"]["id"],
        event["helper"] and event["helper"]["id"],
        event["outcome"],
    )


async def _close_queue(client: httpx2.AsyncClient, setup: Setup) -> None:
    """Close the queue by hand, as staff."""
    _sign_in(client, setup.staff)
    resp = await client.post(f"/api/v1/queues/{setup.queue_id}/close")
    assert resp.status_code == 200


async def _next(signals: AsyncIterator[None]) -> None:
    """Wait for the next signal. Fail when none comes within 2 seconds."""
    await asyncio.wait_for(anext(signals), 2)
