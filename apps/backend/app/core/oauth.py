"""The OAuth client the app signs users in with.

Authlib finds a registered client by attribute lookup, which no type
checker can follow. This module is the one place that does it, and it hands
the rest of the app a typed client.
"""

from typing import Any, Protocol

from authlib.integrations.starlette_client import OAuth
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import settings

GOOGLE_METADATA_URL = (
    "https://accounts.google.com/.well-known/openid-configuration"
)


class OAuthClient(Protocol):
    """The part of an Authlib client that the app uses."""

    async def authorize_redirect(
        self, request: Request, redirect_uri: str, **kwargs: str
    ) -> Response:
        """Answer with a redirect to the provider's consent screen."""
        ...

    async def authorize_access_token(self, request: Request) -> dict[str, Any]:
        """Trade the code the provider sent back for a token and its claims."""
        ...


def _register_google() -> OAuthClient:
    oauth = OAuth()
    oauth.register(  # pyright: ignore[reportUnknownMemberType]
        name="google",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        server_metadata_url=GOOGLE_METADATA_URL,
        client_kwargs={"scope": "openid email profile"},
    )
    return oauth.google  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]


google: OAuthClient = _register_google()
