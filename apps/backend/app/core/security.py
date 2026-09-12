from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings

SESSION_COOKIE_NAME = "oh_queue_session"
DEV_USER_COOKIE_NAME = "dev_user"
_ALGORITHM = "HS256"


def create_session_token(user_id: int, config: Settings) -> str:
    """Sign a session token that identifies the user until it expires.

    Args:
        user_id: The user.
        config: The settings. `SECRET_KEY` signs the token, and
            `SESSION_EXPIRE_MINUTES` sets how long it lasts.

    Returns:
        The token.
    """
    expires_at = datetime.now(UTC) + timedelta(
        minutes=config.SESSION_EXPIRE_MINUTES
    )
    return jwt.encode(
        {"sub": str(user_id), "exp": expires_at},
        config.SECRET_KEY,
        algorithm=_ALGORITHM,
    )


def read_session_token(token: str, config: Settings) -> int | None:
    """Return the user id in a session token, or None if it is not valid.

    Args:
        token: The token.
        config: The settings. The token must be signed with `SECRET_KEY`.

    Returns:
        The user id, or None for a token that is changed, expired, or
        signed with another key.
    """
    try:
        payload = jwt.decode(token, config.SECRET_KEY, algorithms=[_ALGORITHM])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        return None
