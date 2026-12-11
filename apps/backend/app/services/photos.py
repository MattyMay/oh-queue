from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.photos import PHOTO_TYPES, Photo, PhotoTypeError
from app.core.roles import Role
from app.services.access import AccessService, Actor
from app.services.errors import NotFoundError, PermissionDeniedError
from app.services.rules import Action, allowed_actions, check_action
from app.services.system import System


@dataclass(frozen=True, slots=True, kw_only=True)
class _State:
    """What the rules of a user's photo decide from.

    Attributes:
        owner_id: The user whom the photo is of.
        stored: Whether the app has a photo of the user.
    """

    owner_id: int
    stored: bool


def _is_owner_or_staff(actor: Actor, role: Role | None, state: _State) -> bool:
    """Tell whether the actor is the photo's user, or staff in their course."""
    is_owner = not isinstance(actor, System) and actor.id == state.owner_id
    return is_owner or (role is not None and role.includes(Role.staff))


def _is_owner(actor: Actor, _role: Role | None, state: _State) -> bool:
    """Tell whether the actor is the photo's user, or the app itself."""
    return isinstance(actor, System) or actor.id == state.owner_id


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class _Rule:
    """Who may take an action on a user's photo.

    `who` decides from the actor, their highest role in a course where the
    photo's user is a member, and the photo's state. When `needs_photo` is
    true, the photo must be stored.
    """

    who: Callable[[Actor, Role | None, _State], bool]
    needs_photo: bool = True

    def allows(self, actor: Actor, role: Role | None, state: _State) -> bool:
        """Tell whether the actor may take the action now."""
        return self.who(actor, role, state) and (
            state.stored or not self.needs_photo
        )

    def check(
        self, actor: Actor, role: Role | None, state: _State, action: str
    ) -> None:
        """Refuse an actor, or a photo that is not stored.

        Args:
            actor: Who asks.
            role: The actor's highest role in a course where the photo's
                user is a member, if any.
            state: The photo's state.
            action: The action's name, for the error's message.

        Raises:
            PermissionDeniedError: `who` refuses the actor.
            NotFoundError: The action needs a photo, and the app has no photo
                of the user.
        """
        if not self.who(actor, role, state):
            msg = f"You may not {action} this photo"
            raise PermissionDeniedError(msg)
        if self.needs_photo and not state.stored:
            msg = "The user has no photo"
            raise NotFoundError(msg)


class PhotoAction(Action):
    """What an actor may do to a user's photo."""

    read = _Rule(who=_is_owner_or_staff)
    replace = _Rule(who=_is_owner, needs_photo=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class UserPhoto:
    """A user's photo, as the institution's photo source gave it."""

    user_id: int
    data: bytes
    content_type: str


class PhotoService:
    """Keeps the photos that the institution's photo source gives."""

    def __init__(self, db: AsyncSession, access: AccessService) -> None:
        self._db = db
        self._access = access

    async def read(self, actor: Actor, user_id: int) -> UserPhoto:
        """Return a user's photo.

        Args:
            actor: Who asks. The user may read their photo, and so may staff
                of a course where the user is a member, and super users.
            user_id: The user.

        Returns:
            The photo.

        Raises:
            PermissionDeniedError: The actor may not read the photo.
            NotFoundError: The app has no photo of the user.
        """
        role, state = await self._role_and_state(actor, user_id)
        check_action(PhotoAction.read, actor, role, state)
        row = await self._db.get(models.UserPhoto, user_id)
        # A refresh can remove the photo after the check.
        if row is None:
            msg = "The user has no photo"
            raise NotFoundError(msg)
        return UserPhoto(
            user_id=row.user_id, data=row.data, content_type=row.content_type
        )

    async def allowed_actions(
        self, actor: Actor, user_id: int
    ) -> frozenset[PhotoAction]:
        """Return what the actor may do to a user's photo now.

        Args:
            actor: Who asks.
            user_id: The user whom the photo is of.
        """
        role, state = await self._role_and_state(actor, user_id)
        return allowed_actions(PhotoAction, actor, role, state)

    async def replace(
        self, actor: Actor, user_id: int, photo: Photo | None
    ) -> None:
        """Make a photo the user's photo, in place of the one stored.

        Args:
            actor: Who asks. Only the user may replace their photo.
            user_id: The user whom the photo is of.
            photo: The photo from the source, or None when the source has
                no photo of the user. None removes the stored photo.

        Raises:
            PermissionDeniedError: The actor may not replace the photo.
            PhotoTypeError: The photo's type is not in `PHOTO_TYPES`.
        """
        role, state = await self._role_and_state(actor, user_id)
        check_action(PhotoAction.replace, actor, role, state)
        if photo is None:
            await self._db.execute(
                delete(models.UserPhoto).where(
                    models.UserPhoto.user_id == user_id
                )
            )
            return
        if photo.content_type not in PHOTO_TYPES:
            msg = (
                f"The photo source gave a photo of type {photo.content_type!r}"
            )
            raise PhotoTypeError(msg)
        statement = insert(models.UserPhoto).values(
            user_id=user_id, data=photo.data, content_type=photo.content_type
        )
        await self._db.execute(
            statement.on_conflict_do_update(
                index_elements=[models.UserPhoto.user_id],
                set_={
                    "data": statement.excluded.data,
                    "content_type": statement.excluded.content_type,
                    "updated_at": func.now(),
                },
            )
        )

    async def _role_and_state(
        self, actor: Actor, user_id: int
    ) -> tuple[Role | None, _State]:
        """Return what the photo's rules decide from.

        Args:
            actor: Who asks.
            user_id: The user whom the photo is of.

        Returns:
            The actor's highest role in a course where the user is a member,
            and the photo's state.
        """
        role = await self._access.highest_shared_role(actor, user_id)
        stored = await self._db.scalar(
            select(
                select(models.UserPhoto.user_id)
                .where(models.UserPhoto.user_id == user_id)
                .exists()
            )
        )
        return role, _State(owner_id=user_id, stored=bool(stored))
