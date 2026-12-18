import re
from urllib.parse import urlencode

import httpx2
import pytest
from authlib.integrations.starlette_client import OAuthError
from httpx2 import ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import (
    DEV_USER_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    create_session_token,
    read_session_token,
)
from app.main import app
from app.models.user import User
from app.models.user_photo import UserPhoto
from tests.conftest import (
    TEST_SETTINGS,
    FakePhoto,
    FakePhotoSource,
    FakeProvider,
)
from tests.logs import capture_lines, lines

CALLBACK_URL = "/api/v1/auth/callback"
ME_URL = "/api/v1/auth/me"
PUBLIC_OPERATIONS = frozenset(
    {"health", "health_db", "login", "callback", "logout"}
)

dev_auth = pytest.mark.parametrize(
    "config",
    [TEST_SETTINGS.model_copy(update={"DEV_AUTH": True})],
    ids=["dev_auth"],
)


def member(config: Settings, name: str = "tester") -> str:
    """An address that may sign in."""
    return f"{name}@{config.ALLOWED_EMAIL_DOMAIN}"


async def test_login_sends_the_browser_to_the_provider_with_the_callback(
    client: httpx2.AsyncClient, config: Settings
) -> None:
    resp = await client.get("/api/v1/auth/login", follow_redirects=False)

    assert resp.status_code == 302
    assert resp.headers["location"] == (
        f"{FakeProvider.SIGN_IN_URL}?"
        + urlencode({"redirect_uri": f"{config.BACKEND_URL}{CALLBACK_URL}"})
    )


async def test_callback_creates_a_user(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    config: Settings,
) -> None:
    provider.claims = {
        "email": member(config),
        "email_verified": True,
        "given_name": "Test",
        "family_name": "Er",
        "picture": "https://example.com/portrait.jpg",
    }

    resp = await client.get(CALLBACK_URL)

    assert resp.status_code == 303
    assert resp.headers["location"] == config.FRONTEND_URL

    user = (await db.execute(select(User))).scalar_one()
    assert user.email == member(config)
    assert user.first_name == "Test"
    assert user.last_name == "Er"
    assert user.picture_url == "https://example.com/portrait.jpg"
    assert (
        read_session_token(resp.cookies[SESSION_COOKIE_NAME], TEST_SETTINGS)
        == user.id
    )


async def test_callback_updates_a_known_user(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    config: Settings,
) -> None:
    db.add(User(email=member(config), first_name="Old", last_name="Name"))
    await db.commit()
    provider.claims = {
        "email": member(config),
        "email_verified": True,
        "given_name": "New",
        "family_name": "Name",
    }

    resp = await client.get(CALLBACK_URL)

    assert resp.status_code == 303
    user = (await db.execute(select(User))).scalar_one()
    assert user.first_name == "New"


async def test_callback_stores_a_new_address_in_lowercase(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    config: Settings,
) -> None:
    provider.claims = {"email": member(config, "Ada"), "email_verified": True}

    await client.get(CALLBACK_URL)

    user = (await db.execute(select(User))).scalar_one()
    assert user.email == member(config, "ada")


async def test_callback_signs_in_a_known_user_by_an_address_in_another_case(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    config: Settings,
) -> None:
    user = User(email=member(config, "ada"))
    db.add(user)
    await db.commit()
    provider.claims = {"email": member(config, "ADA"), "email_verified": True}

    resp = await client.get(CALLBACK_URL)

    assert (await db.execute(select(User))).scalar_one().id == user.id
    assert (
        read_session_token(resp.cookies[SESSION_COOKIE_NAME], TEST_SETTINGS)
        == user.id
    )


async def test_callback_stores_the_photo_from_the_photo_source(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    photo_source: FakePhotoSource,
    config: Settings,
) -> None:
    provider.claims = {"email": member(config), "email_verified": True}
    photo_source.photo = FakePhoto(b"tester's photo", "image/png")

    await client.get(CALLBACK_URL)

    user = (await db.execute(select(User))).scalar_one()
    photo = (await db.execute(select(UserPhoto))).scalar_one()
    assert photo.user_id == user.id
    assert photo.data == b"tester's photo"
    assert photo.content_type == "image/png"


async def test_callback_keeps_the_stored_photo_when_the_source_fails(  # noqa: PLR0913, PLR0917
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    photo_source: FakePhotoSource,
    config: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider.claims = {"email": member(config), "email_verified": True}
    photo_source.photo = FakePhoto(b"tester's photo")
    await client.get(CALLBACK_URL)
    photo_source.failure = ConnectionError()
    capture_lines(caplog)

    async with httpx2.AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url=client.base_url,
    ) as other:
        resp = await other.get(CALLBACK_URL)

    assert resp.status_code == 303
    assert lines(caplog)[-1]["error"] == "ConnectionError"
    photo = (await db.execute(select(UserPhoto))).scalar_one()
    assert photo.data == b"tester's photo"


async def test_callback_gives_the_photo_source_the_claims_and_access_token(
    client: httpx2.AsyncClient,
    provider: FakeProvider,
    photo_source: FakePhotoSource,
    config: Settings,
) -> None:
    provider.claims = {
        "email": member(config),
        "email_verified": True,
        "preferred_username": "tester",
    }

    await client.get(CALLBACK_URL)

    [sign_in] = photo_source.sign_ins
    assert sign_in.claims["preferred_username"] == "tester"
    assert sign_in.access_token == FakeProvider.ACCESS_TOKEN


async def test_callback_fetches_no_photo_for_a_refused_sign_in(
    client: httpx2.AsyncClient,
    provider: FakeProvider,
    photo_source: FakePhotoSource,
) -> None:
    provider.claims = {
        "email": "outsider@elsewhere.example",
        "email_verified": True,
    }

    await client.get(CALLBACK_URL)

    assert photo_source.sign_ins == []


async def test_callback_turns_away_another_domain(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    config: Settings,
) -> None:
    provider.claims = {
        "email": "outsider@elsewhere.example",
        "email_verified": True,
    }

    resp = await client.get(CALLBACK_URL)

    assert resp.status_code == 303
    assert resp.headers["location"] == f"{config.FRONTEND_URL}/?error=domain"
    assert SESSION_COOKIE_NAME not in resp.cookies
    assert (await db.execute(select(User))).first() is None


async def test_callback_turns_away_an_unverified_address(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    config: Settings,
) -> None:
    provider.claims = {"email": member(config), "email_verified": False}

    resp = await client.get(CALLBACK_URL)

    assert resp.status_code == 303
    assert resp.headers["location"] == f"{config.FRONTEND_URL}/?error=domain"
    assert (await db.execute(select(User))).first() is None


async def test_callback_sends_a_refused_exchange_back_with_an_error(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    config: Settings,
) -> None:
    provider.refusal = OAuthError(error="access_denied")

    resp = await client.get(CALLBACK_URL)

    assert resp.status_code == 303
    assert resp.headers["location"] == f"{config.FRONTEND_URL}/?error=provider"
    assert SESSION_COOKIE_NAME not in resp.cookies
    assert (await db.execute(select(User))).first() is None


async def test_callback_turns_away_userinfo_about_another_subject(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    provider: FakeProvider,
    config: Settings,
) -> None:
    provider.claims = {
        "sub": "someone-else",
        "email": member(config),
        "email_verified": True,
    }

    resp = await client.get(CALLBACK_URL)

    assert resp.status_code == 303
    assert resp.headers["location"] == f"{config.FRONTEND_URL}/?error=provider"
    assert SESSION_COOKIE_NAME not in resp.cookies
    assert (await db.execute(select(User))).first() is None


async def test_every_operation_but_the_public_ones_needs_a_session(
    client: httpx2.AsyncClient,
) -> None:
    operations = served_operations()
    guarded = [
        (method, path, name)
        for method, path, name in operations
        if name not in PUBLIC_OPERATIONS
    ]

    assert PUBLIC_OPERATIONS.issubset(name for _, _, name in operations)
    assert guarded
    for method, path, name in guarded:
        resp = await client.request(method, path)
        assert resp.status_code == 401, name


async def test_me_returns_the_signed_in_user(
    client: httpx2.AsyncClient, db: AsyncSession, config: Settings
) -> None:
    user = User(email=member(config), first_name="Test", last_name="Er")
    db.add(user)
    await db.commit()
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )

    resp = await client.get(ME_URL)

    assert resp.status_code == 200
    assert resp.json() == {
        "id": user.id,
        "email": member(config),
        "first_name": "Test",
        "last_name": "Er",
        "picture_url": None,
        "is_superuser": False,
        "links": {
            "self": {"href": ME_URL, "method": "GET"},
            "photo": None,
        },
    }


async def test_me_links_to_the_users_photo_when_the_app_has_one(
    client: httpx2.AsyncClient, db: AsyncSession, config: Settings
) -> None:
    user = User(email=member(config))
    db.add(user)
    await db.flush()
    db.add(UserPhoto(user_id=user.id, data=b"photo", content_type="image/png"))
    await db.commit()
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )

    resp = await client.get(ME_URL)

    assert resp.json()["links"]["photo"] == {
        "href": f"/api/v1/users/{user.id}/photo",
        "method": "GET",
    }


async def test_me_turns_away_a_deleted_user(client: httpx2.AsyncClient) -> None:
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(404, TEST_SETTINGS)
    )

    resp = await client.get(ME_URL)

    assert resp.status_code == 401


async def test_logout_clears_the_session(
    client: httpx2.AsyncClient, db: AsyncSession, config: Settings
) -> None:
    user = User(email=member(config))
    db.add(user)
    await db.commit()
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )

    resp = await client.post("/api/v1/auth/logout")

    assert resp.status_code == 204
    set_cookie = resp.headers["set-cookie"]
    assert set_cookie.startswith(f'{SESSION_COOKIE_NAME}=""')
    assert "Max-Age=0" in set_cookie


async def test_the_dev_cookie_signs_nobody_in_without_dev_auth(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    client.cookies.set(DEV_USER_COOKIE_NAME, "anyone@elsewhere.example")

    resp = await client.get(ME_URL)

    assert resp.status_code == 401
    assert (await db.execute(select(User))).first() is None


@dev_auth
async def test_the_dev_cookie_adds_a_new_user(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    client.cookies.set(DEV_USER_COOKIE_NAME, "anyone@elsewhere.example")

    resp = await client.get(ME_URL)

    assert resp.status_code == 200
    user = (await db.execute(select(User))).scalar_one()
    assert user.email == "anyone@elsewhere.example"
    assert resp.json()["id"] == user.id


@pytest.mark.parametrize(
    "config",
    [
        TEST_SETTINGS.model_copy(
            update={"DEV_AUTH": True, "DEV_SUPERUSERS": ["Boss@example.test"]}
        )
    ],
    ids=["dev_superusers"],
)
@pytest.mark.parametrize(
    ("email", "superuser"),
    [
        ("Boss@example.test", True),
        ("boss@EXAMPLE.test", True),
        ("other@example.test", False),
    ],
)
async def test_the_dev_cookie_makes_only_dev_super_users_super_users(
    client: httpx2.AsyncClient, email: str, *, superuser: bool
) -> None:
    client.cookies.set(DEV_USER_COOKIE_NAME, email)

    resp = await client.get(ME_URL)

    assert resp.json()["is_superuser"] is superuser


@dev_auth
async def test_the_dev_cookie_signs_in_a_known_user(
    client: httpx2.AsyncClient, db: AsyncSession, config: Settings
) -> None:
    user = User(email=member(config), first_name="Test")
    db.add(user)
    await db.commit()
    client.cookies.set(DEV_USER_COOKIE_NAME, member(config))

    resp = await client.get(ME_URL)

    assert resp.status_code == 200
    assert resp.json()["id"] == user.id
    assert resp.json()["first_name"] == "Test"


@dev_auth
async def test_the_dev_cookie_signs_in_a_known_user_by_another_case(
    client: httpx2.AsyncClient, db: AsyncSession, config: Settings
) -> None:
    user = User(email=member(config, "ada"))
    db.add(user)
    await db.commit()
    client.cookies.set(DEV_USER_COOKIE_NAME, member(config, "Ada"))

    resp = await client.get(ME_URL)

    assert resp.json()["id"] == user.id


@dev_auth
async def test_a_session_outranks_the_dev_cookie(
    client: httpx2.AsyncClient, db: AsyncSession, config: Settings
) -> None:
    user = User(email=member(config))
    db.add(user)
    await db.commit()
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )
    client.cookies.set(DEV_USER_COOKIE_NAME, "someone@elsewhere.example")

    resp = await client.get(ME_URL)

    assert resp.json()["id"] == user.id
    assert len((await db.execute(select(User))).all()) == 1


def served_operations() -> list[tuple[str, str, str]]:
    """List the method, a path, and the name of every operation served.

    Each path parameter takes the value 1.
    """
    return [
        (
            method.upper(),
            re.sub(r"\{[^}]+\}", "1", path),
            operation["operationId"],
        )
        for path, methods in app.openapi()["paths"].items()
        for method, operation in methods.items()
    ]
