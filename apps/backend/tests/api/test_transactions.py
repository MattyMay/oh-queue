from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

import httpx2
from httpx2 import ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)

from app.api.deps import get_session_factory
from app.core.security import SESSION_COOKIE_NAME, create_session_token
from app.db.session import session_factory
from app.main import app
from app.models.course import Course
from app.models.user import User
from tests.conftest import TEST_SETTINGS

BODY = {"name": "EECS 280", "timezone": "America/Detroit"}


class _CommitFailedError(Exception):
    """A commit that the database refused."""


class _FailingCommitSession(AsyncSession):
    """A session whose commit always fails."""

    async def commit(self) -> None:
        """Fail, the way a commit the database refuses does."""
        raise _CommitFailedError


async def test_a_request_commits_what_it_writes(
    db: AsyncSession, other_db: AsyncSession, engine: AsyncEngine
) -> None:
    user_id = await _add_super_user(db)

    async with _client(session_factory(engine), user_id) as client:
        resp = await client.post("/api/v1/courses", json=BODY)

    assert resp.status_code == 201
    assert await other_db.scalar(select(Course.name)) == BODY["name"]


async def test_a_commit_that_fails_answers_500(
    db: AsyncSession, engine: AsyncEngine
) -> None:
    user_id = await _add_super_user(db)
    failing = async_sessionmaker(engine, class_=_FailingCommitSession)

    async with _client(failing, user_id) as client:
        resp = await client.post("/api/v1/courses", json=BODY)

    assert resp.status_code == 500


async def _add_super_user(db: AsyncSession) -> int:
    """Add a super user, and commit. Return their id."""
    user = User(email="root@school.example", is_superuser=True)
    db.add(user)
    await db.commit()
    return user.id


@asynccontextmanager
async def _client(
    factory: Callable[[], AsyncSession], user_id: int
) -> AsyncGenerator[httpx2.AsyncClient]:
    """A client of the app whose requests open sessions from a factory.

    The app's own `get_db` runs, so each request is a real transaction. The
    client is signed in as a user, and gets a 500 as a response.
    """
    app.dependency_overrides[get_session_factory] = lambda: factory
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx2.AsyncClient(
        transport=transport, base_url="http://test"
    ) as client:
        client.cookies.set(
            SESSION_COOKIE_NAME, create_session_token(user_id, TEST_SETTINGS)
        )
        yield client
    app.dependency_overrides.clear()
