from app.core.security import create_session_token, read_session_token
from tests.conftest import TEST_SETTINGS


def test_a_changed_session_token_is_refused() -> None:
    token = create_session_token(7, TEST_SETTINGS)
    changed = token[:-1] + ("a" if token[-1] != "a" else "b")

    assert read_session_token(changed, TEST_SETTINGS) is None


def test_a_token_signed_with_another_key_is_refused() -> None:
    other = TEST_SETTINGS.model_copy(
        update={"SECRET_KEY": "another-key-of-at-least-thirty-two-bytes"}
    )
    token = create_session_token(7, other)

    assert read_session_token(token, TEST_SETTINGS) is None
