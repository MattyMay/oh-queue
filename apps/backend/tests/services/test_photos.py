import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.photos import PhotoTypeError
from app.models.user import User as UserRow
from app.models.user_photo import UserPhoto
from app.services.photos import PhotoService
from app.services.users import User, to_user
from tests.conftest import FakePhoto


async def add_user(db: AsyncSession) -> User:
    """Add a user."""
    row = UserRow(email="ada@school.example")
    db.add(row)
    await db.commit()
    return to_user(row)


async def stored_photos(db: AsyncSession) -> list[UserPhoto]:
    """Return every stored photo."""
    return list((await db.scalars(select(UserPhoto))).all())


async def test_replace_stores_the_photo(db: AsyncSession) -> None:
    user = await add_user(db)

    await PhotoService(db).replace(user, FakePhoto(b"ada", "image/png"))

    [photo] = await stored_photos(db)
    assert photo.user_id == user.id
    assert photo.data == b"ada"
    assert photo.content_type == "image/png"


async def test_replace_puts_the_new_photo_in_place_of_the_stored_one(
    db: AsyncSession,
) -> None:
    user = await add_user(db)
    await PhotoService(db).replace(user, FakePhoto(b"old"))

    await PhotoService(db).replace(user, FakePhoto(b"new", "image/webp"))

    [photo] = await stored_photos(db)
    assert photo.data == b"new"
    assert photo.content_type == "image/webp"


async def test_replace_with_no_photo_removes_the_stored_one(
    db: AsyncSession,
) -> None:
    user = await add_user(db)
    await PhotoService(db).replace(user, FakePhoto(b"old"))

    await PhotoService(db).replace(user, None)

    assert await stored_photos(db) == []


async def test_replace_refuses_a_photo_of_a_type_the_app_does_not_serve(
    db: AsyncSession,
) -> None:
    user = await add_user(db)

    with pytest.raises(PhotoTypeError):
        await PhotoService(db).replace(
            user, FakePhoto(b"<svg/>", "image/svg+xml")
        )

    assert await stored_photos(db) == []
