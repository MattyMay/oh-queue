"""The OpenID Connect client the app signs users in with.

Authlib finds a registered client by attribute lookup, which no type
checker can follow. This module is the one place that does it, and it hands
the rest of the app a typed client.
"""

from typing import Any, Protocol

import httpx2
from authlib.integrations.starlette_client import OAuth
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import Settings, settings


class OAuthClient(Protocol):
    """The part of an Authlib client that the app uses."""

    async def authorize_redirect(
        self, request: Request, redirect_uri: str, **kwargs: str
    ) -> Response:
        """Answer with a redirect to the provider's consent screen."""
        ...

    async def authorize_access_token(self, request: Request) -> dict[str, Any]:
        """Trade the code the provider sent back for a token.

        The token holds the verified claims of the ID token in `userinfo`.
        """
        ...

    async def userinfo(self, *, token: dict[str, Any]) -> dict[str, Any]:
        """Read the claims about the user from the userinfo endpoint."""
        ...


def register_provider(
    config: Settings, transport: httpx2.AsyncBaseTransport | None = None
) -> OAuthClient:
    """Build the client for the provider that the settings name.

    The client uses the authorization code flow with PKCE (`S256`). It finds
    the provider's endpoints from `OIDC_DISCOVERY_URL` when it first needs
    them.

    Args:
        config: The settings that name the provider and the client.
        transport: Carries the client's requests to the provider. The
            default is the network.

    Returns:
        The client.
    """
    oauth = OAuth()
    oauth.register(
        name="provider",
        client_id=config.OIDC_CLIENT_ID,
        client_secret=config.OIDC_CLIENT_SECRET,
        server_metadata_url=config.OIDC_DISCOVERY_URL,
        client_kwargs={
            "scope": "openid email profile",
            "code_challenge_method": "S256",
            **({"transport": transport} if transport else {}),
        },
    )
    return oauth.provider


provider: OAuthClient = register_provider(settings)
