"""A photo source that reads each person's photo from a file."""

import asyncio
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

# A username can be part of a file name: it has no slash, and does not start
# with a dot.
USERNAME = re.compile(r"[a-z0-9][a-z0-9._@-]*")


class SignIn(Protocol):
    """The part of oh-queue's sign-in that this source reads."""

    @property
    def claims(self) -> Mapping[str, Any]:
        """The verified claims from the sign-in provider."""
        ...


@dataclass(frozen=True)
class Photo:
    """A person's photo.

    Attributes:
        data: The image.
        content_type: The media type of the image.
    """

    data: bytes
    content_type: str


class FilePhotoSource:
    """Reads each person's photo from a file named by their username.

    The photo of the user `jdoe` is `jdoe.jpg`, `jdoe.png`, or `jdoe.webp`.
    """

    def __init__(self, directory: Path) -> None:
        """Make a source that reads photos from a directory.

        Args:
            directory: The directory that holds the photos.
        """
        self._directory = directory

    async def fetch(self, sign_in: SignIn) -> Photo | None:
        """Read the photo of the person who signed in.

        Args:
            sign_in: The sign-in. Its claim `preferred_username` names the
                person.

        Returns:
            The photo, or None when the directory has none for the person.

        Raises:
            ValueError: The claims have no username, or one that cannot be
                part of a file name.
            LookupError: The directory has more than one photo for the person.
        """
        username = username_of(sign_in)
        return await asyncio.to_thread(self._read, username)

    def _read(self, username: str) -> Photo | None:
        found = [
            (path, content_type)
            for suffix, content_type in CONTENT_TYPES.items()
            if (path := self._directory / f"{username}{suffix}").is_file()
        ]
        if not found:
            return None
        if len(found) > 1:
            msg = f"more than one photo for {username!r}"
            raise LookupError(msg)
        path, content_type = found[0]
        return Photo(data=path.read_bytes(), content_type=content_type)


def username_of(sign_in: SignIn) -> str:
    """Return the username in a sign-in's claims, in lowercase.

    Args:
        sign_in: The sign-in.

    Returns:
        The claim `preferred_username`, in lowercase.

    Raises:
        ValueError: The claim is missing, or cannot be part of a file name.
    """
    username = sign_in.claims.get("preferred_username")
    if not isinstance(username, str):
        msg = "the sign-in has no preferred_username claim"
        raise ValueError(msg)  # noqa: TRY004
    username = username.lower()
    if not USERNAME.fullmatch(username):
        msg = "the username cannot be part of a file name"
        raise ValueError(msg)
    return username
