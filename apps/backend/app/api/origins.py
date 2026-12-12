"""Refuse requests that a page on another origin sends in a user's name."""

from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status

from app.api.deps import AppSettings

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_ALLOWED_FETCH_SITES = frozenset({"same-origin", "none"})


async def refuse_cross_origin_writes(
    request: Request, config: AppSettings
) -> None:
    """Answer 403 to a write that a browser sends from another origin.

    A browser sends the session cookie with a request from any page on the
    same site, and a site can hold many origins, such as the subdomains of
    a university. The cookie alone therefore does not show that the app's
    own page sent the request.

    A browser tells where a request comes from in `Sec-Fetch-Site`, and in
    `Origin`. A page cannot change either one. A write is allowed when
    `Sec-Fetch-Site` is `same-origin` or `none`. Without that header, it is
    allowed when `Origin` is the origin of `FRONTEND_URL`. A request with
    neither header does not come from a browser, such as a request from a
    command-line client, and it is allowed. A read is always allowed.

    Raises:
        HTTPException: 403, when the write comes from another origin.
    """
    if request.method in _SAFE_METHODS:
        return
    fetch_site = request.headers.get("sec-fetch-site")
    origin = request.headers.get("origin")
    if fetch_site is not None:
        allowed = fetch_site in _ALLOWED_FETCH_SITES
    elif origin is not None:
        allowed = origin.lower() == _origin_of(config.FRONTEND_URL)
    else:
        allowed = True
    if not allowed:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "A page on another origin may not change data",
        )


def _origin_of(url: str) -> str:
    """Return the origin of a URL, in lower case, as a browser sends it."""
    parts = urlsplit(url.lower())
    return f"{parts.scheme}://{parts.netloc}"
