from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.db.duplicates import DuplicateError, savepoint_unless_duplicate


@dataclass(frozen=True, slots=True, kw_only=True)
class User:
    """A person who signed in through the identity provider."""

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

    The address matches in any case. A new user gets it in lowercase. Two
    transactions that add the same user at once get the same row.

    Args:
        db: The database session.
        email: The user's address.

    Returns:
        The row.
    """
    email = email.lower()
    known = await find_row(db, email)
    if known is not None:
        return known
    row = models.User(email=email)
    try:
        async with savepoint_unless_duplicate(db, models.USER_EMAIL_KEY):
            db.add(row)
    except DuplicateError:
        result = await db.execute(
            select(models.User).where(models.User.email == email)
        )
        return result.scalar_one()
    return row


async def find_row(db: AsyncSession, email: str) -> models.User | None:
    """Return the row of the user with an address, in any case.

    Args:
        db: The database session.
        email: The user's address.

    Returns:
        The row, or None when no user has the address.
    """
    return (
        await db.execute(
            select(models.User).where(models.User.email == email.lower())
        )
    ).scalar_one_or_none()
