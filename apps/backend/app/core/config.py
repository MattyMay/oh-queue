from functools import lru_cache

from pydantic import computed_field
from pydantic_core import MultiHostUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "dev-insecure-secret-change-me-in-production"  # noqa: S105
"""The development value of `SECRET_KEY`. Anyone can sign a session with it."""


class Settings(BaseSettings):
    """Application settings, loaded from environment variables / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    PROJECT_NAME: str = "oh-queue"
    # The deployed version, such as a dated release tag. Each log line
    # holds it.
    APP_VERSION: str = "dev"
    API_V1_PREFIX: str = "/api/v1"

    # Public origins, as the browser reaches them. The OAuth redirect URI is
    # built from BACKEND_URL, so it stays correct behind the Vite dev proxy.
    BACKEND_URL: str = "http://localhost:8000"
    FRONTEND_URL: str = "http://localhost:5173"

    # The OpenID Connect provider that signs users in: its discovery URL,
    # which ends in `/.well-known/openid-configuration`, and the app's
    # client there.
    OIDC_DISCOVERY_URL: str = ""
    OIDC_CLIENT_ID: str = ""
    OIDC_CLIENT_SECRET: str = ""
    ALLOWED_EMAIL_DOMAIN: str = "umich.edu"

    # The address that the dev server's debugger listens on. The debugger
    # runs any code that it is sent, so keep it off the network.
    LISTEN_HOST: str = "127.0.0.1"

    # Takes a `dev_user=<email address>` cookie as a signed-in user,
    # without the provider. Development only.
    DEV_AUTH: bool = False
    # Addresses that the `dev_user` cookie signs in as super users, as a
    # JSON list. Development only.
    DEV_SUPERUSERS: list[str] = []

    # The institution's photo source, as `module:callable`. The module is
    # outside this repo. Empty names no source.
    PHOTO_SOURCE: str = ""

    # Signs the session cookie. Set a real secret outside development.
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    SESSION_EXPIRE_MINUTES: int = 60 * 24 * 7
    # Cookies are sent over HTTP in development.
    # Set true where the site is HTTPS.
    SECURE_COOKIES: bool = False

    POSTGRES_USER: str = "ohqueue"
    POSTGRES_PASSWORD: str = "ohqueue"  # noqa: S105
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "ohqueue"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        """Async SQLAlchemy connection URL (asyncpg driver)."""
        return str(
            MultiHostUrl.build(
                scheme="postgresql+asyncpg",
                username=self.POSTGRES_USER,
                password=self.POSTGRES_PASSWORD,
                host=self.POSTGRES_HOST,
                port=self.POSTGRES_PORT,
                path=self.POSTGRES_DB,
            )
        )


@lru_cache
def get_settings() -> Settings:
    """Read the settings once, from the environment and `.env`."""
    return Settings()


settings = get_settings()
