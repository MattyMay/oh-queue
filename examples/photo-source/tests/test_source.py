from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from school_photos.source import FilePhotoSource

IMAGE = b"the bytes of an image"


@dataclass(frozen=True)
class FakeSignIn:
    """A sign-in with the claims a test gives."""

    claims: Mapping[str, Any]


def signed_in(username: str) -> FakeSignIn:
    return FakeSignIn(claims={"preferred_username": username})


@pytest.mark.parametrize(
    ("file_name", "content_type"),
    [
        ("jdoe.jpg", "image/jpeg"),
        ("jdoe.png", "image/png"),
        ("jdoe.webp", "image/webp"),
    ],
)
async def test_fetch_reads_the_photo_with_the_type_of_its_suffix(
    tmp_path: Path, file_name: str, content_type: str
) -> None:
    (tmp_path / file_name).write_bytes(IMAGE)

    photo = await FilePhotoSource(tmp_path).fetch(signed_in("jdoe"))

    assert photo is not None
    assert (photo.data, photo.content_type) == (IMAGE, content_type)


async def test_fetch_finds_the_photo_of_a_username_in_any_case(
    tmp_path: Path,
) -> None:
    (tmp_path / "jdoe.jpg").write_bytes(IMAGE)

    photo = await FilePhotoSource(tmp_path).fetch(signed_in("JDoe"))

    assert photo is not None
    assert photo.data == IMAGE


async def test_fetch_returns_none_when_the_person_has_no_photo(
    tmp_path: Path,
) -> None:
    (tmp_path / "other.jpg").write_bytes(IMAGE)

    assert await FilePhotoSource(tmp_path).fetch(signed_in("jdoe")) is None


async def test_fetch_refuses_a_sign_in_with_no_username(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        await FilePhotoSource(tmp_path).fetch(FakeSignIn(claims={}))


@pytest.mark.parametrize("username", ["../jdoe", "a/b", ".jdoe", ""])
async def test_fetch_refuses_a_username_that_is_not_a_file_name(
    tmp_path: Path, username: str
) -> None:
    photos = tmp_path / "photos"
    photos.mkdir()
    (tmp_path / "jdoe.jpg").write_bytes(IMAGE)

    with pytest.raises(ValueError):  # noqa: PT011
        await FilePhotoSource(photos).fetch(signed_in(username))


async def test_fetch_refuses_a_person_with_more_than_one_photo(
    tmp_path: Path,
) -> None:
    (tmp_path / "jdoe.jpg").write_bytes(IMAGE)
    (tmp_path / "jdoe.png").write_bytes(IMAGE)

    with pytest.raises(LookupError):
        await FilePhotoSource(tmp_path).fetch(signed_in("jdoe"))
