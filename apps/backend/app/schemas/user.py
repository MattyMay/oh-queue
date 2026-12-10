from typing import Self

from pydantic import ConfigDict

from app.schemas import endpoints
from app.schemas.link import AllowedActions, LinkPublic
from app.schemas.response import ResponseSchema
from app.services.photos import PhotoAction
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


class MeLinksPublic(ResponseSchema):
    """The requests the signed-in user may send about themselves now.

    An action's link is null when the user may not take it now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    photo: LinkPublic | None
    """The user's photo from the institution's photo source. Null when the
    app has none."""


class MePublic(UserPublic):
    """The signed-in user, with their links."""

    links: MeLinksPublic

    @classmethod
    def of_me(cls, user: User, photo_actions: frozenset[PhotoAction]) -> Self:
        """Build the public form of the signed-in user.

        Args:
            user: The signed-in user.
            photo_actions: What the user may do to their own photo now.
        """
        allowed = AllowedActions(photo_actions)
        return cls(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            picture_url=user.picture_url,
            is_superuser=user.is_superuser,
            links=MeLinksPublic(
                self=endpoints.read_me(),
                photo=allowed.link(
                    PhotoAction.read, endpoints.read_user_photo(user_id=user.id)
                ),
            ),
        )
