from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import models


@dataclass(frozen=True, slots=True, kw_only=True)
class User:
    """A person who signed in with their university Google account."""

    id: int
    email: str
    first_name: str
    last_name: str
    picture_url: str | None
    is_superuser: bool


def to_user(row: models.User) -> User:
    """Copy a user row into a `User`.

    Args:
        row: The row.

    Returns:
        The user.
    """
    return User(
        id=row.id,
        email=row.email,
        first_name=row.first_name,
        last_name=row.last_name,
        picture_url=row.picture_url,
        is_superuser=row.is_superuser,
    )


async def find_or_add_row(db: AsyncSession, email: str) -> models.User:
    """Return the row of the user with an address, adding it if it is new.

    Two transactions that add the same user at once get the same row.

    Args:
        db: The database session.
        email: The user's address.

    Returns:
        The row.
    """
    row = await db.scalar(
        insert(models.User)
        .values(email=email)
        .on_conflict_do_nothing(index_elements=[models.User.email])
        .returning(models.User)
    )
    if row is not None:
        return row
    result = await db.execute(
        select(models.User).where(models.User.email == email)
    )
    return result.scalar_one()


async def find_row(db: AsyncSession, email: str) -> models.User | None:
    """Return the row of the user with an address.

    Args:
        db: The database session.
        email: The user's address.

    Returns:
        The row, or None when no user has the address.
    """
    return (
        await db.execute(select(models.User).where(models.User.email == email))
    ).scalar_one_or_none()
