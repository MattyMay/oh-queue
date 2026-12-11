"""Users, and the photos the institution's photo source gives of them."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, Photos
from app.api.responses import FORBIDDEN, NOT_FOUND, UNAUTHORIZED
from app.core.photos import PHOTO_TYPES

router = APIRouter(prefix="/users", tags=["users"])

PHOTO_CACHE_SECONDS = 300
"""How long a browser may show a photo before it asks again."""


@router.get(
    "/{user_id}/photo",
    response_class=Response,
    responses={
        status.HTTP_200_OK: {
            "description": f"The photo: {', '.join(sorted(PHOTO_TYPES))}",
            "content": {"image/*": {}},
        },
        **UNAUTHORIZED,
        **FORBIDDEN,
        **NOT_FOUND,
    },
)
async def read_user_photo(
    user_id: int, user: CurrentUser, photos: Photos
) -> Response:
    """Return a user's photo from the institution's photo source.

    The user may read it, and so may staff of a course where the user is a
    member, and super users.
    """
    photo = await photos.read(user, user_id)
    return Response(
        photo.data,
        media_type=photo.content_type,
        headers={
            "Cache-Control": f"private, max-age={PHOTO_CACHE_SECONDS}",
            "X-Content-Type-Options": "nosniff",
        },
    )
