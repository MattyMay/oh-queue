"""Photo sources for the loader to load, written as an institution would.

This module does not import the app. A source needs only the right shape.
"""

from dataclasses import dataclass
from typing import Any

PHOTO_DATA = b"\xff\xd8\xff\xe0 a photo"
"""The image that `build` returns for each person."""


@dataclass(frozen=True)
class _Photo:
    data: bytes
    content_type: str


class _OnePhotoSource:
    """Has one photo, for everyone."""

    async def fetch(self, sign_in: Any) -> _Photo | None:  # noqa: ANN401, ARG002
        """Return the same photo for each person."""
        return _Photo(data=PHOTO_DATA, content_type="image/jpeg")


def build() -> _OnePhotoSource:
    """Return a source that has one photo, for everyone."""
    return _OnePhotoSource()


def build_no_source() -> object:
    """Return an object that is not a photo source."""
    return object()
