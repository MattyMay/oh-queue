from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.photos import PHOTO_TYPES, Photo, PhotoTypeError
from app.services.users import User


class PhotoService:
    """Keeps the photos that the institution's photo source gives."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def replace(self, actor: User, photo: Photo | None) -> None:
        """Make a photo the actor's own photo, in place of the one stored.

        Args:
            actor: The user who signed in. The photo is of them.
            photo: The photo from the source, or None when the source has
                no photo of the actor. None removes the stored photo.

        Raises:
            PhotoTypeError: The photo's type is not in `PHOTO_TYPES`.
        """
        if photo is None:
            await self._db.execute(
                delete(models.UserPhoto).where(
                    models.UserPhoto.user_id == actor.id
                )
            )
            return
        if photo.content_type not in PHOTO_TYPES:
            msg = (
                f"The photo source gave a photo of type {photo.content_type!r}"
            )
            raise PhotoTypeError(msg)
        statement = insert(models.UserPhoto).values(
            user_id=actor.id, data=photo.data, content_type=photo.content_type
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
