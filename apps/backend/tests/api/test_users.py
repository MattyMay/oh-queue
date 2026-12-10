import httpx2
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import SESSION_COOKIE_NAME, create_session_token
from app.models.user import User
from app.models.user_photo import UserPhoto
from tests.conftest import TEST_SETTINGS


async def add_user(db: AsyncSession, email: str) -> User:
    """Add a user."""
    user = User(email=email)
    db.add(user)
    await db.commit()
    return user


def sign_in(client: httpx2.AsyncClient, user: User) -> None:
    """Send the client's requests as a user."""
    client.cookies.set(
        SESSION_COOKIE_NAME, create_session_token(user.id, TEST_SETTINGS)
    )


async def test_read_user_photo_answers_with_the_image(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    user = await add_user(db, "ada@school.example")
    db.add(
        UserPhoto(user_id=user.id, data=b"\x89PNG", content_type="image/png")
    )
    await db.commit()
    sign_in(client, user)

    resp = await client.get(f"/api/v1/users/{user.id}/photo")

    assert resp.status_code == 200
    assert resp.content == b"\x89PNG"
    assert resp.headers["content-type"] == "image/png"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["cache-control"].startswith("private")


async def test_read_user_photo_refuses_a_reader_the_rule_refuses(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    user = await add_user(db, "ada@school.example")
    stranger = await add_user(db, "grace@school.example")
    sign_in(client, stranger)

    resp = await client.get(f"/api/v1/users/{user.id}/photo")

    assert resp.status_code == 403


async def test_read_user_photo_finds_no_photo_when_the_app_has_none(
    client: httpx2.AsyncClient, db: AsyncSession
) -> None:
    user = await add_user(db, "ada@school.example")
    sign_in(client, user)

    resp = await client.get(f"/api/v1/users/{user.id}/photo")

    assert resp.status_code == 404
