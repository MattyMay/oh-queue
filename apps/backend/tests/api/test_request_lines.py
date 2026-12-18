import httpx2
import pytest
from httpx2 import ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_calendar_feed
from app.core.hours import HoursSource
from app.core.roles import Role
from app.core.security import SESSION_COOKIE_NAME, create_session_token
from app.main import app
from app.models.course import Course, CourseMember
from app.models.entry import Entry
from app.models.queue import Queue
from app.models.queue_calendar import QueueCalendar
from app.models.user import User
from tests.conftest import TEST_SETTINGS
from tests.logs import capture_lines, only_line


@pytest.fixture(autouse=True)
def _capture(caplog: pytest.LogCaptureFixture) -> None:
    capture_lines(caplog)


async def test_a_request_writes_one_line_with_its_route_and_its_reader(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user, course, queue = await _member_of_a_queue(db, Role.student)
    _sign_in(client, user)

    resp = await client.get(f"/api/v1/queues/{queue.id}")

    assert resp.status_code == 200
    written = only_line(caplog)
    assert written == written | {
        "kind": "request",
        "request_id": resp.headers["X-Request-ID"],
        "method": "GET",
        "route": "/api/v1/queues/{queue_id}",
        "status": 200,
        "user_id": user.id,
        "superuser": False,
        "role": "student",
        "course_id": course.id,
        "queue_id": queue.id,
    }


async def test_a_request_keeps_the_id_it_brings(
    client: httpx2.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    resp = await client.get(
        "/api/v1/health", headers={"X-Request-ID": "f3a9-17"}
    )

    assert resp.headers["X-Request-ID"] == "f3a9-17"
    assert only_line(caplog)["request_id"] == "f3a9-17"


@pytest.mark.parametrize("given", ["a b", "x" * 65, ""])
async def test_a_request_gets_a_new_id_for_one_that_is_not_plain(
    client: httpx2.AsyncClient, caplog: pytest.LogCaptureFixture, given: str
) -> None:
    resp = await client.get("/api/v1/health", headers={"X-Request-ID": given})

    request_id = resp.headers["X-Request-ID"]
    assert request_id not in {given, ""}
    assert only_line(caplog)["request_id"] == request_id


async def test_a_signed_out_request_has_no_user(
    client: httpx2.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    resp = await client.get("/api/v1/auth/me")

    assert resp.status_code == 401
    written = only_line(caplog)
    assert (written["user_id"], written["superuser"]) == (None, None)
    assert written["error"] == "HTTPException"


async def test_a_refused_request_notes_the_class_of_its_error(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user, _course, queue = await _member_of_a_queue(db, None)
    queue_id = queue.id
    _sign_in(client, user)

    resp = await client.get(f"/api/v1/queues/{queue_id}")

    assert resp.status_code == 403
    written = only_line(caplog)
    assert (written["error"], written["role"], written["queue_id"]) == (
        "PermissionDeniedError",
        None,
        queue_id,
    )


async def test_an_invalid_request_notes_the_class_of_its_error(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user, _course, queue = await _member_of_a_queue(db, Role.student)
    _sign_in(client, user)

    resp = await client.post(
        f"/api/v1/queues/{queue.id}/entries", json={"description": ""}
    )

    assert resp.status_code == 422
    assert only_line(caplog)["error"] == "RequestValidationError"


async def test_an_unknown_path_has_no_route(
    client: httpx2.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    resp = await client.get("/api/v1/nothing-here")

    assert resp.status_code == 404
    assert only_line(caplog)["route"] is None


async def test_an_entry_change_notes_its_event_and_outcome(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user, _course, queue = await _member_of_a_queue(db, Role.student)
    entry = Entry(queue_id=queue.id, student_id=user.id, description="Help")
    db.add(entry)
    await db.commit()
    _sign_in(client, user)

    resp = await client.post(f"/api/v1/entries/{entry.id}/leave")

    assert resp.status_code == 200
    written = only_line(caplog)
    assert written == written | {
        "entry_id": entry.id,
        "queue_id": queue.id,
        "entry_event": "closed",
        "outcome": "left",
    }


async def test_a_sync_that_fails_notes_the_calendar_error(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user, _course, queue = await _member_of_a_queue(db, Role.admin)
    await _add_calendar(db, queue)
    _sign_in(client, user)

    resp = await client.post(f"/api/v1/queues/{queue.id}/calendar/sync")

    assert resp.status_code == 502
    assert only_line(caplog)["error"] == "CalendarSyncError"


async def test_an_unexpected_error_answers_500_and_writes_the_line(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user, _course, queue = await _member_of_a_queue(db, Role.admin)
    queue_id = queue.id
    await _add_calendar(db, queue)
    _sign_in(client, user)
    app.dependency_overrides[get_calendar_feed] = _BrokenFeed

    async with _client_that_answers_errors(client) as other:
        resp = await other.post(f"/api/v1/queues/{queue_id}/calendar/sync")

    assert resp.status_code == 500
    written = only_line(caplog)
    assert written == written | {
        "status": 500,
        "error": "RuntimeError",
        "request_id": resp.headers["X-Request-ID"],
        "queue_id": queue_id,
    }


class _BrokenFeed:
    """A calendar feed with a bug."""

    async def fetch(self, url: str) -> bytes:
        """Fail as a bug does."""
        raise RuntimeError(url)


def _client_that_answers_errors(
    client: httpx2.AsyncClient,
) -> httpx2.AsyncClient:
    """Return a client like `client` that gets the app's 500 answers.

    The test client raises the app's error instead.
    """
    return httpx2.AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url=client.base_url,
        cookies=client.cookies,
    )


async def _member_of_a_queue(
    db: AsyncSession, role: Role | None
) -> tuple[User, Course, Queue]:
    """Add a user, a course with a queue, and the user's role in it."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    user = User(email="tester@school.example")
    db.add_all([course, user])
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add(queue)
    if role is not None:
        db.add(CourseMember(course_id=course.id, user_id=user.id, role=role))
    await db.commit()
    return user, course, queue


async def _add_calendar(db: AsyncSession, queue: Queue) -> None:
    """Give a queue a calendar whose feed the test sets no answer for."""
    queue.hours_source = HoursSource.calendar
    db.add(
        QueueCalendar(
            queue_id=queue.id,
            url="https://calendar.example/feed.ics",
            pattern="lab",
        )
    )
    await db.commit()


def _sign_in(client: httpx2.AsyncClient, user: User) -> None:
    """Sign the client in as a user."""
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )
