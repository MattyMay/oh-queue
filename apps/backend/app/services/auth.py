from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.config import Settings
from app.core.security import create_session_token, read_session_token
from app.services.errors import SignInRefusedError
from app.services.users import User, find_or_add_row, to_user


@dataclass(frozen=True, slots=True, kw_only=True)
class Identity:
    """Who an identity provider says a person is."""

    email: str
    email_verified: bool
    first_name: str
    last_name: str
    picture_url: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SignedIn:
    """A user who signed in, and the token of their new session."""

    user: User
    session_token: str


class AuthService:
    """Signs users in, and finds who signed in."""

    def __init__(self, db: AsyncSession, config: Settings) -> None:
        self._db = db
        self._config = config

    async def sign_in(self, identity: Identity) -> SignedIn:
        """Store the user for an identity, and start a session for them.

        A new user is added. A known user takes the name and picture from
        the identity.

        Args:
            identity: Who the provider says the person is.

        Returns:
            The user, and the token of their session.

        Raises:
            SignInRefusedError: The provider did not verify the address, or
                the address is outside the domain that may sign in.
        """
        if not identity.email_verified or not self._email_allowed(
            identity.email
        ):
            msg = "The address may not sign in"
            raise SignInRefusedError(msg)
        row = await find_or_add_row(self._db, identity.email)
        row.first_name = identity.first_name
        row.last_name = identity.last_name
        row.picture_url = identity.picture_url
        await self._db.flush()
        return SignedIn(
            user=to_user(row),
            session_token=create_session_token(row.id, self._config),
        )

    async def current_user(
        self, session_token: str | None, dev_email: str | None
    ) -> User | None:
        """Return the user a request comes from.

        A valid session outranks `dev_email`. `dev_email` counts only when
        `DEV_AUTH` is on. It signs in the user with that address, and adds
        them when they are new. An address in `DEV_SUPERUSERS`, in any case,
        becomes a super user.

        Args:
            session_token: The session token, if the request has one.
            dev_email: The address from the development cookie, if the
                request has one.

        Returns:
            The user, or None when nobody is signed in.
        """
        user_id = (
            read_session_token(session_token, self._config)
            if session_token
            else None
        )
        row = (
            await self._db.get(models.User, user_id)
            if user_id is not None
            else None
        )
        if row is None and self._config.DEV_AUTH and dev_email:
            row = await find_or_add_row(self._db, dev_email)
            if row.email in {
                address.lower() for address in self._config.DEV_SUPERUSERS
            }:
                row.is_superuser = True
            await self._db.flush()
        return to_user(row) if row is not None else None

    def _email_allowed(self, email: str) -> bool:
        """Tell if the address belongs to a domain that may sign in."""
        domain = self._config.ALLOWED_EMAIL_DOMAIN
        if not domain:
            return bool(email)
        return email.lower().endswith(f"@{domain.lower()}")
