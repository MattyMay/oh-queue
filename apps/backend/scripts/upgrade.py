"""Upgrade the database to head, unless the database is ahead of this code.

The database is ahead when one of its revisions is not a migration of this
code. Then the command leaves the database as it is, and succeeds.

Usage:
    python -m scripts.upgrade
"""

import asyncio
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from alembic import command
from app.core.config import settings

BACKEND = Path(__file__).resolve().parent.parent


def main() -> int:
    """Run the command. Return the process exit code."""
    upgrade(alembic_config(settings.database_url))
    return 0


def alembic_config(database_url: str) -> Config:
    """The Alembic configuration that migrates the database at a URL."""
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def upgrade(config: Config) -> bool:
    """Upgrade the database to head, unless the database is ahead of this code.

    Args:
        config: The Alembic configuration. Its `sqlalchemy.url` names the
            database.

    Returns:
        Whether the database was upgraded.
    """
    unknown = asyncio.run(_current_revisions(config)) - _known_revisions(config)
    if unknown:
        print(
            f"The database is at revision {', '.join(sorted(unknown))}, which "
            "this code does not have. The database stays as it is."
        )
        return False
    command.upgrade(config, "head")
    return True


async def _current_revisions(config: Config) -> set[str]:
    """The revisions that the database is at."""
    engine = create_async_engine(
        config.get_main_option("sqlalchemy.url", ""), poolclass=NullPool
    )
    async with engine.connect() as connection:
        revisions = await connection.run_sync(_heads)
    await engine.dispose()
    return revisions


def _heads(connection: Connection) -> set[str]:
    """The revisions in the database's version table."""
    return set(MigrationContext.configure(connection).get_current_heads())


def _known_revisions(config: Config) -> set[str]:
    """The revisions of this code's migrations."""
    script = ScriptDirectory.from_config(config)
    return {revision.revision for revision in script.walk_revisions()}


if __name__ == "__main__":
    raise SystemExit(main())
