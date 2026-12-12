"""Sign-in with the OpenID Connect provider that the settings name.

The browser hits `/auth/login`, signs in at the provider, and comes back to
`/auth/callback`. The callback stores the user and answers with a session
cookie, then sends the browser back to the frontend.
"""

from typing import Any
from urllib.parse import urlencode

from authlib.integrations.starlette_client import OAuthError
from fastapi import APIRouter, Request, Response, status
from fastapi.responses import RedirectResponse

from app.api.deps import (
    AppSettings,
    Auth,
    CurrentUser,
    OidcClient,
    PhotoRefresh,
    Photos,
)
from app.api.responses import FORBIDDEN, UNAUTHORIZED
from app.core.config import Settings
from app.core.log_lines import LogLine
from app.core.photos import SignIn
from app.core.security import SESSION_COOKIE_NAME
from app.schemas.user import MePublic
from app.services.auth import Identity
from app.services.errors import SignInRefusedError

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get(
    "/login",
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
)
async def login(
    request: Request, provider: OidcClient, config: AppSettings
) -> Response:
    """Send the browser to the provider's sign-in page."""
    redirect_uri = f"{config.BACKEND_URL}{config.API_V1_PREFIX}/auth/callback"
    return await provider.authorize_redirect(request, redirect_uri)


@router.get(
    "/callback",
    status_code=status.HTTP_303_SEE_OTHER,
    response_class=RedirectResponse,
)
async def callback(
    request: Request,
    provider: OidcClient,
    auth: Auth,
    config: AppSettings,
    photos: PhotoRefresh,
) -> Response:
    """Complete the OpenID Connect exchange, then sign the user in.

    The claims come from the provider's userinfo endpoint, because an ID
    token can leave claims out. After the answer is sent, the user's photo
    is fetched from the institution's photo source and stored.

    When the provider does not complete the exchange, such as when the user
    cancels or the sign-in started in another tab, the browser goes back to
    the frontend with `error=provider`. So does a userinfo answer about
    another subject than the ID token's.
    """
    try:
        token = await provider.authorize_access_token(request)
    except OAuthError as error:
        LogLine.current().add(error=type(error).__name__)
        return _redirect_to_frontend(config, error="provider")
    claims = await provider.userinfo(token=token)
    if claims.get("sub") != token["userinfo"]["sub"]:
        LogLine.current().add(error="UserinfoSubjectMismatch")
        return _redirect_to_frontend(config, error="provider")
    identity = _identity(claims)
    try:
        signed_in = await auth.sign_in(identity)
    except SignInRefusedError as error:
        LogLine.current().add(error=type(error).__name__)
        return _redirect_to_frontend(config, error="domain")

    photos.refresh_after_response(
        signed_in.user,
        SignIn(claims=claims, access_token=token["access_token"]),
    )
    response = _redirect_to_frontend(config)
    _hold_session(response, signed_in.session_token, config)
    return response


@router.get("/me", responses=UNAUTHORIZED)
async def read_me(current_user: CurrentUser, photos: Photos) -> MePublic:
    """Return the signed-in user, with the link to their photo."""
    photo_actions = await photos.allowed_actions(current_user, current_user.id)
    return MePublic.of_me(current_user, photo_actions)


@router.post(
    "/logout", status_code=status.HTTP_204_NO_CONTENT, responses=FORBIDDEN
)
async def logout() -> Response:
    """Clear the session cookie."""
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE_NAME, httponly=True, samesite="lax")
    return response


def _identity(claims: dict[str, Any]) -> Identity:
    """Read who the provider says the person is from the userinfo claims."""
    picture_url = claims.get("picture")
    return Identity(
        email=str(claims.get("email", "")),
        email_verified=bool(claims.get("email_verified")),
        first_name=str(claims.get("given_name", "")),
        last_name=str(claims.get("family_name", "")),
        picture_url=str(picture_url) if picture_url else None,
    )


def _hold_session(
    response: Response, session_token: str, config: Settings
) -> None:
    """Put the session token in a cookie on the response."""
    response.set_cookie(
        SESSION_COOKIE_NAME,
        session_token,
        max_age=config.SESSION_EXPIRE_MINUTES * 60,
        httponly=True,
        samesite="lax",
        secure=config.SECURE_COOKIES,
    )


def _redirect_to_frontend(
    config: Settings, error: str | None = None
) -> RedirectResponse:
    """Send the browser back to the frontend, with an error if there is one."""
    url = config.FRONTEND_URL
    if error is not None:
        url = f"{url}/?{urlencode({'error': error})}"
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)
