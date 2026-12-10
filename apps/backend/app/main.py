from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from fastapi.routing import APIRoute
from starlette.middleware.sessions import SessionMiddleware

from app.api.errors import add_error_handlers
from app.api.request_lines import RequestLines
from app.api.router import api_router
from app.core.config import DEFAULT_SECRET_KEY, Settings, settings
from app.core.log_lines import configure_logging
from app.core.photos import load_photo_source
from app.db.changes import QueueChanges
from app.db.queries import count_queries


def create_app(config: Settings) -> FastAPI:
    """Build the app with its middleware and routes.

    Args:
        config: The settings the app runs on.

    Raises:
        RuntimeError: If `DEV_AUTH` is on, `DEV_SUPERUSERS` names anyone,
            or `SECRET_KEY` has its development value, where cookies are
            secure.
        ValueError, ImportError, AttributeError, TypeError: If
            `PHOTO_SOURCE` does not name a photo source that builds. See
            `load_photo_source`.
    """
    if config.DEV_AUTH and config.SECURE_COOKIES:
        msg = (
            "DEV_AUTH signs anyone in without the provider. Turn it off where "
            "the site is served over HTTPS (SECURE_COOKIES=true)."
        )
        raise RuntimeError(msg)
    if config.DEV_SUPERUSERS and config.SECURE_COOKIES:
        msg = (
            "DEV_SUPERUSERS makes super users without a check. Empty it "
            "where the site is served over HTTPS (SECURE_COOKIES=true)."
        )
        raise RuntimeError(msg)
    if config.SECRET_KEY == DEFAULT_SECRET_KEY and config.SECURE_COOKIES:
        msg = (
            "SECRET_KEY has its development value, so anyone can sign a "
            "session. Set a random value where the site is served over HTTPS "
            "(SECURE_COOKIES=true)."
        )
        raise RuntimeError(msg)

    photo_source = load_photo_source(config.PHOTO_SOURCE)

    app = FastAPI(
        title=config.PROJECT_NAME,
        openapi_url=f"{config.API_V1_PREFIX}/openapi.json",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        swagger_ui_oauth2_redirect_url="/api/docs/oauth2-redirect",
        generate_unique_id_function=_operation_id,
        lifespan=_listen_for_queue_changes(config),
    )

    # Holds the OAuth state, nonce, and PKCE verifier between the redirect to
    # the provider and the callback. It is not the sign-in session; that is a
    # signed cookie.
    app.add_middleware(
        SessionMiddleware,
        secret_key=config.SECRET_KEY,
        session_cookie="oh_queue_oauth",
        same_site="lax",
        https_only=config.SECURE_COOKIES,
    )

    app.state.photo_source = photo_source
    app.add_middleware(RequestLines, version=config.APP_VERSION)
    add_error_handlers(app)
    app.include_router(api_router, prefix=config.API_V1_PREFIX)
    return app


def _listen_for_queue_changes(
    config: Settings,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Build the lifespan that hears queue changes while the app runs.

    It keeps the listener in `app.state.queue_changes`.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        changes = QueueChanges(config.database_url)
        await changes.start()
        app.state.queue_changes = changes
        try:
            yield
        finally:
            await changes.stop()

    return lifespan


def _operation_id(route: APIRoute) -> str:
    """Name an operation after its route function, for generated clients."""
    return route.name


configure_logging()
count_queries()
app = create_app(settings)
