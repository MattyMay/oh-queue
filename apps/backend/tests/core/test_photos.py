import pytest

from app.core.photos import SignIn, load_photo_source
from tests.photo_sources import PHOTO_DATA

SIGN_IN = SignIn(
    claims={"sub": "1", "preferred_username": "ada"},
    access_token="t",  # noqa: S106
)


async def test_an_empty_path_loads_a_source_with_no_photos() -> None:
    source = load_photo_source("")

    assert await source.fetch(SIGN_IN) is None


async def test_a_path_loads_the_source_that_its_callable_builds() -> None:
    source = load_photo_source("tests.photo_sources:build")

    photo = await source.fetch(SIGN_IN)

    assert photo is not None
    assert photo.data == PHOTO_DATA


def test_a_path_without_a_callable_is_refused() -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        load_photo_source("tests.photo_sources")


def test_a_callable_that_builds_no_photo_source_is_refused() -> None:
    with pytest.raises(TypeError):
        load_photo_source("tests.photo_sources:build_no_source")
