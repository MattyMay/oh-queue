"""Dependencies shared by the route modules.

This module builds the services. It is the one module in the API layer that
sees the database session.
"""

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import (
    BackgroundTasks,
    Cookie,
    Depends,
    HTTPException,
    Request,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.log_lines import LogLine
from app.core.oauth import OAuthClient, provider
from app.core.photos import PhotoSource, SignIn
from app.core.security import DEV_USER_COOKIE_NAME, SESSION_COOKIE_NAME
from app.db.changes import QueueChanges
from app.db.session import AsyncSessionLocal, transaction
from app.services.access import AccessService
from app.services.auth import AuthService
from app.services.calendars import (
    CalendarFeed,
    CalendarService,
    HttpCalendarFeed,
)
from app.services.courses import CourseService
from app.services.entries import EntryService
from app.services.health import HealthService
from app.services.members import MemberService
from app.services.photos import PhotoService
from app.services.queues import QueueService
from app.services.schedules import ScheduleService
from app.services.users import User

AppSettings = Annotated[Settings, Depends(get_settings)]


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the factory for the sessions that requests use."""
    return AsyncSessionLocal


_SessionFactory = Annotated[
    async_sessionmaker[AsyncSession], Depends(get_session_factory)
]


async def get_db(factory: _SessionFactory) -> AsyncGenerator[AsyncSession]:
    """Yield the session of a request.

    The request is one transaction. It commits when the route returns, and
    rolls back when the route raises.
    """
    async with factory() as session, transaction(session):
        yield session


# With the default scope, FastAPI commits after it sends the response, so a
# request whose commit fails still answers with success.
_Db = Annotated[AsyncSession, Depends(get_db, scope="function")]


def get_oidc_client() -> OAuthClient:
    """Return the OpenID Connect client that signs users in."""
    return provider


OidcClient = Annotated[OAuthClient, Depends(get_oidc_client)]


def get_photo_source(request: Request) -> PhotoSource:
    """Return the institution's photo source, which the app built at start."""
    return request.app.state.photo_source


_Source = Annotated[PhotoSource, Depends(get_photo_source)]


class PhotoRefresher:
    """Fetches the photo of a user who signed in, and stores it."""

    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        source: PhotoSource,
        background: BackgroundTasks,
    ) -> None:
        self._factory = factory
        self._source = source
        self._background = background

    def refresh_after_response(self, user: User, sign_in: SignIn) -> None:
        """Refresh the user's photo after the response is sent.

        A failure then does not change the response. It fails the request's
        log line.

        Args:
            user: The user who signed in.
            sign_in: What the provider gave the app at sign-in.
        """
        self._background.add_task(self.refresh, user, sign_in)

    async def refresh(self, user: User, sign_in: SignIn) -> None:
        """Fetch the user's photo from the source, then store it.

        The fetch runs before the transaction opens, so a slow source holds
        no connection to the database.

        Args:
            user: The user who signed in.
            sign_in: What the provider gave the app at sign-in.

        Raises:
            Exception: The source could not answer. The stored photo stays.
            PhotoTypeError: The source returned a photo of a type that the
                app does not serve.
        """
        photo = await self._source.fetch(sign_in)
        async with self._factory() as session, transaction(session):
            await PhotoService(session, AccessService(session)).replace(
                user, user.id, photo
            )


def get_photo_refresher(
    factory: _SessionFactory, source: _Source, background: BackgroundTasks
) -> PhotoRefresher:
    """Return what stores the photo of a user who signed in."""
    return PhotoRefresher(factory, source, background)


PhotoRefresh = Annotated[PhotoRefresher, Depends(get_photo_refresher)]


def get_auth_service(db: _Db, config: AppSettings) -> AuthService:
    """Return the service that signs users in."""
    return AuthService(db, config)


Auth = Annotated[AuthService, Depends(get_auth_service)]


def get_access_service(db: _Db) -> AccessService:
    """Return the service that decides who may do what."""
    return AccessService(db)


Access = Annotated[AccessService, Depends(get_access_service)]


def get_course_service(db: _Db, access: Access) -> CourseService:
    """Return the service for courses."""
    return CourseService(db, access)


Courses = Annotated[CourseService, Depends(get_course_service)]


def get_queue_service(
    db: _Db, access: Access, courses: Courses
) -> QueueService:
    """Return the service for the queues of courses."""
    return QueueService(db, access, courses)


Queues = Annotated[QueueService, Depends(get_queue_service)]


def get_schedule_service(
    db: _Db, access: Access, queues: Queues
) -> ScheduleService:
    """Return the service for the schedules of queues."""
    return ScheduleService(db, access, queues)


Schedules = Annotated[ScheduleService, Depends(get_schedule_service)]


def get_entry_service(db: _Db, access: Access, queues: Queues) -> EntryService:
    """Return the service for the entries of queues."""
    return EntryService(db, access, queues)


Entries = Annotated[EntryService, Depends(get_entry_service)]


def get_member_service(
    db: _Db, access: Access, courses: Courses, entries: Entries
) -> MemberService:
    """Return the service for the members of courses."""
    return MemberService(db, access, courses, entries)


Members = Annotated[MemberService, Depends(get_member_service)]


def get_photo_service(db: _Db, access: Access) -> PhotoService:
    """Return the service that keeps users' photos."""
    return PhotoService(db, access)


Photos = Annotated[PhotoService, Depends(get_photo_service)]


def get_calendar_feed() -> CalendarFeed:
    """Return what reads calendar feeds from the network."""
    return HttpCalendarFeed()


Feed = Annotated[CalendarFeed, Depends(get_calendar_feed)]


def get_calendar_service(
    db: _Db, access: Access, queues: Queues, feed: Feed
) -> CalendarService:
    """Return the service that takes open times from calendars."""
    return CalendarService(db, access, queues, feed)


Calendars = Annotated[CalendarService, Depends(get_calendar_service)]


def get_queue_changes(request: Request) -> QueueChanges:
    """Return what hears the changes to queues in this process."""
    changes: QueueChanges = request.app.state.queue_changes
    return changes


Changes = Annotated[QueueChanges, Depends(get_queue_changes)]


def get_health_service(db: _Db) -> HealthService:
    """Return the service that checks what the app depends on."""
    return HealthService(db)


Health = Annotated[HealthService, Depends(get_health_service)]


async def get_current_user(
    auth: Auth,
    session: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
    dev_user: Annotated[str | None, Cookie(alias=DEV_USER_COOKIE_NAME)] = None,
) -> User:
    """Return the signed-in user, or answer 401 without a valid session.

    The user's id and super user status go on the request's log line.
    """
    user = await auth.current_user(session, dev_user)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    LogLine.current().add(user_id=user.id, superuser=user.is_superuser)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
