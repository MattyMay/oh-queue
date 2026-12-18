import asyncio
from collections.abc import AsyncGenerator, Generator
from dataclasses import dataclass
from typing import Any, NoReturn, override
from urllib.parse import urlencode

import httpx2
import pytest
from alembic.config import Config
from authlib.integrations.starlette_client import OAuthError
from httpx2 import ASGITransport
from sqlalchemy import Executable, text
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from app.api.deps import (
    get_calendar_feed,
    get_db,
    get_oidc_client,
    get_photo_source,
    get_session_factory,
)
from app.core.config import Settings, get_settings, settings
from app.core.oauth import OAuthClient
from app.core.photos import Photo, PhotoSource, SignIn
from app.db.base import Base
from app.db.changes import QueueChanges
from app.db.session import session_factory, transaction
from app.main import app
from app.services.calendars import CalendarFeed
from app.services.errors import CalendarSyncError
from scripts import check_server
from scripts.upgrade import alembic_config

TEST_DATABASE = "test"
SCRATCH_DATABASE = "scratch"

# The tests state the configuration they run against, so that the machine
# running them cannot change what they mean.
TEST_SETTINGS = settings.model_copy(
    update={
        "ALLOWED_EMAIL_DOMAIN": "school.example",
        "BACKEND_URL": "http://backend.example",
        "FRONTEND_URL": "http://frontend.example",
        "DEV_AUTH": False,
        "PHOTO_SOURCE": "",
    }
)


class FakeProvider(OAuthClient):
    """Stands in for the identity provider.

    It answers with the claims the test gives it. The ID token's subject is
    `SUBJECT`, and the userinfo claims have the same subject unless the test
    gives another.
    """

    SIGN_IN_URL = "https://provider.example/authorize"
    """Where the fake sends the browser to sign in."""

    SUBJECT = "subject-1"
    """The subject of the ID token."""

    ACCESS_TOKEN = "access-token-1"  # noqa: S105
    """The access token that the exchange gives."""

    def __init__(self) -> None:
        self.claims: dict[str, Any] = {}
        self.refusal: OAuthError | None = None

    @override
    async def authorize_redirect(
        self, request: Request, redirect_uri: str, **kwargs: str
    ) -> Response:
        """Answer the way a provider does: a redirect to its sign-in page."""
        query = urlencode({"redirect_uri": redirect_uri, **kwargs})
        return RedirectResponse(f"{self.SIGN_IN_URL}?{query}", status_code=302)

    @override
    async def authorize_access_token(self, request: Request) -> dict[str, Any]:
        """Answer the token exchange with an ID token for `SUBJECT`.

        Raises:
            OAuthError: The refusal the test set, if any.
        """
        if self.refusal is not None:
            raise self.refusal
        return {
            "access_token": self.ACCESS_TOKEN,
            "userinfo": {"sub": self.SUBJECT},
        }

    @override
    async def userinfo(self, *, token: dict[str, Any]) -> dict[str, Any]:
        """Answer with the claims the test set."""
        return {"sub": self.SUBJECT, **self.claims}


class FakeCalendarFeed:
    """Stands in for the network, with the feeds a test sets.

    A URL with no feed answers as a feed that is not found.
    """

    def __init__(self) -> None:
        self.feeds: dict[str, bytes] = {}

    async def fetch(self, url: str) -> bytes:
        """Return the feed the test set for a URL."""
        if url not in self.feeds:
            msg = "The calendar answered with status 404"
            raise CalendarSyncError(msg)
        return self.feeds[url]


@dataclass(frozen=True)
class FakePhoto:
    """A photo that a test gives the fake photo source."""

    data: bytes
    content_type: str = "image/jpeg"


class FakePhotoSource:
    """Stands in for an institution's photo source.

    It answers each fetch with the photo the test set, or raises the
    failure the test set. It keeps each sign-in it was given.
    """

    def __init__(self) -> None:
        self.photo: Photo | None = None
        self.failure: Exception | None = None
        self.sign_ins: list[SignIn] = []

    async def fetch(self, sign_in: SignIn) -> Photo | None:
        """Return the photo the test set.

        Raises:
            Exception: The failure the test set, if any.
        """
        self.sign_ins.append(sign_in)
        if self.failure is not None:
            raise self.failure
        return self.photo


@pytest.fixture
def photo_source() -> FakePhotoSource:
    """The institution's photo source that the app reads."""
    return FakePhotoSource()


@pytest.fixture
def calendar_feed() -> FakeCalendarFeed:
    """The calendar feeds the app reads."""
    return FakeCalendarFeed()


@pytest.fixture
def provider() -> FakeProvider:
    """The OAuth provider the app signs users in against."""
    return FakeProvider()


@pytest.fixture
def config() -> Settings:
    """The settings the app runs on during a test."""
    return TEST_SETTINGS


@pytest.fixture
def monkeypatch() -> NoReturn:
    """Refuse pytest's own `monkeypatch`. Inject the dependency instead."""
    pytest.fail(
        "Do not monkeypatch. Inject the dependency, for example with "
        "app.dependency_overrides."
    )


@pytest.fixture(scope="session")
def server() -> URL:
    """The URL of the test server's own database, with the server started."""
    return check_server.start()


@pytest.fixture(scope="session")
async def _schema(server: URL) -> None:
    """Build the test database's tables once for the whole run."""
    await _build_schema(server)


@pytest.fixture(scope="session")
async def _engine(
    server: URL, _schema: None
) -> AsyncGenerator[AsyncEngine, None]:
    """The engine of the test database, whose pool every test shares."""
    engine = create_async_engine(_test_database_url(server))
    yield engine
    await engine.dispose()


@pytest.fixture
async def engine(_engine: AsyncEngine) -> AsyncEngine:
    """The engine of the test database, with every table empty."""
    async with _engine.begin() as connection:
        for statement in _empty_every_table():
            await connection.execute(statement)
    return _engine


@pytest.fixture
async def db(engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    """A session on the test database, with every table empty.

    Its commits are real.
    """
    async with session_factory(engine)() as session:
        yield session


@pytest.fixture
async def other_db(engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    """A second session on the test database, as another request has."""
    async with session_factory(engine)() as session:
        yield session


@pytest.fixture
async def queue_changes(
    server: URL, _schema: None
) -> AsyncGenerator[QueueChanges, None]:
    """A listener for queue changes in the test database, started."""
    changes = QueueChanges(
        _test_database_url(server).render_as_string(hide_password=False)
    )
    await changes.start()
    yield changes
    await changes.stop()


@pytest.fixture
async def client(  # noqa: PLR0913, PLR0917
    engine: AsyncEngine,
    db: AsyncSession,
    provider: FakeProvider,
    config: Settings,
    calendar_feed: FakeCalendarFeed,
    photo_source: FakePhotoSource,
) -> AsyncGenerator[httpx2.AsyncClient, None]:
    """An HTTP client that talks to the app.

    The app uses the test database, provider, settings, calendar feeds, and
    photo source. Each request runs in a transaction on the `db` session.
    So a test cannot see whether a request committed, and a request that
    rolls back also undoes the work on `db` that is not committed yet. Work
    after a response, such as storing a photo, opens its own sessions on
    the test database.
    """

    async def use_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with transaction(db):
            yield db

    def use_fake_provider() -> OAuthClient:
        return provider

    def use_test_settings() -> Settings:
        return config

    def use_fake_feed() -> CalendarFeed:
        return calendar_feed

    def use_fake_photo_source() -> PhotoSource:
        return photo_source

    def use_test_session_factory() -> async_sessionmaker[AsyncSession]:
        return session_factory(engine)

    app.dependency_overrides[get_db] = use_test_db
    app.dependency_overrides[get_oidc_client] = use_fake_provider
    app.dependency_overrides[get_settings] = use_test_settings
    app.dependency_overrides[get_calendar_feed] = use_fake_feed
    app.dependency_overrides[get_photo_source] = use_fake_photo_source
    app.dependency_overrides[get_session_factory] = use_test_session_factory
    transport = ASGITransport(app=app)
    async with httpx2.AsyncClient(
        transport=transport, base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
def scratch(server: URL) -> Generator[Config, None, None]:
    """The Alembic configuration of an empty database of its own."""
    url = server.render_as_string(hide_password=False)
    drop = f'DROP DATABASE IF EXISTS "{SCRATCH_DATABASE}" WITH (FORCE)'
    run_statement(url, drop)
    run_statement(url, f'CREATE DATABASE "{SCRATCH_DATABASE}"')
    yield alembic_config(
        server.set(database=SCRATCH_DATABASE).render_as_string(
            hide_password=False
        )
    )
    run_statement(url, drop)


async def _build_schema(server: URL) -> None:
    """Add the test database if it is missing, then build its tables anew."""
    await _create_test_database(server)
    engine = create_async_engine(_test_database_url(server), poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()


async def _create_test_database(server: URL) -> None:
    """Add the test database to the server, unless it is already there."""
    engine = create_async_engine(
        server, isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with engine.connect() as connection:
        exists = await connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": TEST_DATABASE},
        )
        if exists is None:
            await connection.execute(text(f'CREATE DATABASE "{TEST_DATABASE}"'))
    await engine.dispose()


def _test_database_url(server: URL) -> URL:
    """The connection URL of the test database on the test server."""
    return server.set(database=TEST_DATABASE)


def _empty_every_table() -> list[Executable]:
    """Return the statements that empty every table and restart its ids.

    The tables are deleted from in an order that each foreign key allows.
    """
    deletes = [
        table.delete() for table in reversed(Base.metadata.sorted_tables)
    ]
    restart = text(
        "SELECT setval(format('%I.%I', schemaname, sequencename)::regclass, "
        "1, false) FROM pg_sequences WHERE schemaname = current_schema()"
    )
    return [*deletes, restart]


def run_statement(
    url: str, statement: str, parameters: dict[str, str] | None = None
) -> None:
    """Run one statement on the database at a URL, outside a transaction.

    Args:
        url: The database URL.
        statement: The SQL. It names each parameter as `:name`.
        parameters: The value of each parameter.
    """
    asyncio.run(_run_statement(url, statement, parameters or {}))


async def _run_statement(
    url: str, statement: str, parameters: dict[str, str]
) -> None:
    """Run one statement on the database at a URL, outside a transaction."""
    engine = create_async_engine(
        url, isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with engine.connect() as connection:
        await connection.execute(text(statement), parameters)
    await engine.dispose()


def first_column(config: Config, query: str) -> list[str]:
    """Run a query on the database of an Alembic configuration.

    Returns:
        The first column of the query's rows.
    """
    return asyncio.run(
        _first_column(config.get_main_option("sqlalchemy.url", ""), query)
    )


async def _first_column(url: str, query: str) -> list[str]:
    """Run a query on the database at a URL. Return its first column."""
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as connection:
        rows = (await connection.scalars(text(query))).all()
    await engine.dispose()
    return list(rows)
