"""Sign-in with Google OAuth 2.0 (OpenID Connect).

The browser hits `/auth/login/google`, consents at Google, and comes back to
`/auth/callback/google`. The callback stores the user and answers with a
session cookie, then sends the browser back to the frontend.
"""

from typing import Any
from urllib.parse import urlencode

from authlib.integrations.starlette_client import OAuthError
from fastapi import APIRouter, Request, Response, status
from fastapi.responses import RedirectResponse

from app.api.deps import AppSettings, Auth, CurrentUser, GoogleClient
from app.api.responses import UNAUTHORIZED
from app.core.config import Settings
from app.core.log_lines import LogLine
from app.core.security import SESSION_COOKIE_NAME
from app.schemas.user import UserPublic
from app.services.auth import Identity
from app.services.errors import SignInRefusedError

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get(
    "/login/google",
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
)
async def login_google(
    request: Request, google: GoogleClient, config: AppSettings
) -> Response:
    """Send the browser to Google's consent screen."""
    redirect_uri = (
        f"{config.BACKEND_URL}{config.API_V1_PREFIX}/auth/callback/google"
    )
    hint: dict[str, str] = {}
    if config.ALLOWED_EMAIL_DOMAIN:
        hint["hd"] = config.ALLOWED_EMAIL_DOMAIN
    return await google.authorize_redirect(request, redirect_uri, **hint)


@router.get(
    "/callback/google",
    status_code=status.HTTP_303_SEE_OTHER,
    response_class=RedirectResponse,
)
async def callback_google(
    request: Request, google: GoogleClient, auth: Auth, config: AppSettings
) -> Response:
    """Complete the OAuth exchange, then sign the user in.

    When Google does not complete the exchange, such as when the user
    cancels or the sign-in started in another tab, the browser goes back to
    the frontend with `error=google`.
    """
    try:
        token = await google.authorize_access_token(request)
    except OAuthError as error:
        LogLine.current().add(error=type(error).__name__)
        return _redirect_to_frontend(config, error="google")
    identity = _identity(token.get("userinfo") or {})
    try:
        session_token = await auth.sign_in(identity)
    except SignInRefusedError as error:
        LogLine.current().add(error=type(error).__name__)
        return _redirect_to_frontend(config, error="domain")

    response = _redirect_to_frontend(config)
    _hold_session(response, session_token, config)
    return response


@router.get("/me", responses=UNAUTHORIZED)
async def read_me(current_user: CurrentUser) -> UserPublic:
    """Return the signed-in user."""
    return UserPublic.of(current_user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout() -> Response:
    """Clear the session cookie."""
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE_NAME, httponly=True, samesite="lax")
    return response


def _identity(claims: dict[str, Any]) -> Identity:
    """Read who Google says the person is from the ID token's claims."""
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
