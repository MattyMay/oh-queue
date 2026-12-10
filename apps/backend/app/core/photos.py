"""The interface of an institution's photo source, and how the app loads one.

A source is code outside this repo. The setting `PHOTO_SOURCE` names it as
`module:callable`. The interface is structural, so a source does not need to
import the app.
"""

import importlib
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

PHOTO_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
"""The media types of the photos that the app stores and serves."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SignIn:
    """What the provider gave the app when a person signed in.

    Attributes:
        claims: The verified claims from the provider's userinfo endpoint.
        access_token: The provider's access token, for a source that calls
            the provider's own API.
    """

    claims: dict[str, Any]
    access_token: str


class Photo(Protocol):
    """A photo of a person."""

    @property
    def data(self) -> bytes:
        """The image file."""
        ...

    @property
    def content_type(self) -> str:
        """The media type of the image: one of `PHOTO_TYPES`."""
        ...


@runtime_checkable
class PhotoSource(Protocol):
    """Gets an institution's photo of a person."""

    async def fetch(self, sign_in: SignIn) -> Photo | None:
        """Return the photo of the person who signed in.

        Args:
            sign_in: What the provider gave the app at sign-in.

        Returns:
            The photo, or None when the institution has no photo of the
            person that it may show. The photo's media type is one of
            `PHOTO_TYPES`.

        Raises:
            Exception: The source could not answer, such as when its
                database is down. None means only that there is no photo.
        """
        ...


class PhotoTypeError(Exception):
    """A photo source returned a photo whose type is not in `PHOTO_TYPES`."""


class NoPhotoSource:
    """The source of a deployment that names none. It has no photos."""

    async def fetch(self, sign_in: SignIn) -> Photo | None:  # noqa: ARG002
        """Return None."""
        return None


def load_photo_source(spec: str) -> PhotoSource:
    """Build the photo source that a `module:callable` path names.

    The callable takes no arguments, and returns the source.

    Args:
        spec: The path, such as `school_photos:build`. Empty names no
            source.

    Returns:
        The source. When `spec` is empty, a `NoPhotoSource`.

    Raises:
        ValueError: `spec` is not in the form `module:callable`.
        ImportError: The module cannot be imported.
        AttributeError: The module has no such callable.
        TypeError: The callable did not return a photo source.
    """
    if not spec:
        return NoPhotoSource()
    module_name, _, attr = spec.partition(":")
    if not module_name or not attr:
        msg = f"PHOTO_SOURCE={spec!r} is not in the form module:callable"
        raise ValueError(msg)
    build = getattr(importlib.import_module(module_name), attr)
    source = build()
    if not isinstance(source, PhotoSource):
        msg = f"PHOTO_SOURCE={spec!r} returned an object with no fetch method"
        raise TypeError(msg)
    return source
