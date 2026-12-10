import pytest

from app.core.config import DEFAULT_SECRET_KEY
from app.main import create_app
from tests.conftest import TEST_SETTINGS


def test_the_app_refuses_dev_auth_with_secure_cookies() -> None:
    config = TEST_SETTINGS.model_copy(
        update={"DEV_AUTH": True, "SECURE_COOKIES": True}
    )

    with pytest.raises(RuntimeError):
        create_app(config)


def test_the_app_refuses_the_development_secret_key_with_secure_cookies() -> (
    None
):
    config = TEST_SETTINGS.model_copy(
        update={"SECRET_KEY": DEFAULT_SECRET_KEY, "SECURE_COOKIES": True}
    )

    with pytest.raises(RuntimeError):
        create_app(config)


def test_the_app_refuses_dev_super_users_with_secure_cookies() -> None:
    config = TEST_SETTINGS.model_copy(
        update={
            "DEV_SUPERUSERS": ["admin@example.test"],
            "SECURE_COOKIES": True,
            "SECRET_KEY": "a-real-secret",
        }
    )

    with pytest.raises(RuntimeError):
        create_app(config)


def test_the_app_starts_with_secure_cookies_and_a_real_key() -> None:
    config = TEST_SETTINGS.model_copy(
        update={
            "SECRET_KEY": "a-random-production-key-of-32-bytes-or-more",
            "SECURE_COOKIES": True,
        }
    )

    create_app(config)


def test_the_app_refuses_a_photo_source_that_does_not_import() -> None:
    config = TEST_SETTINGS.model_copy(
        update={"PHOTO_SOURCE": "no_such_photo_module:build"}
    )

    with pytest.raises(ImportError):
        create_app(config)
