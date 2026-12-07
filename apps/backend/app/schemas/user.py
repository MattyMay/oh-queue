from typing import Self

from app.schemas.response import ResponseSchema
from app.services.users import User


class UserPublic(ResponseSchema):
    """A user, as the API returns it."""

    id: int
    email: str
    first_name: str
    last_name: str
    picture_url: str | None
    is_superuser: bool

    @classmethod
    def of(cls, user: User) -> Self:
        """Build the public form of a user."""
        return cls(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            picture_url=user.picture_url,
            is_superuser=user.is_superuser,
        )
