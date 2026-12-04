import asyncio
from collections.abc import Generator

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from scripts.upgrade import alembic_config, upgrade

SCRATCH_DATABASE = f"{settings.POSTGRES_DB}_upgrade"
DROP = f'DROP DATABASE IF EXISTS "{SCRATCH_DATABASE}" WITH (FORCE)'
UNKNOWN_REVISION = "f00dfeed0000"
ADD_UNKNOWN_REVISION = "INSERT INTO alembic_version VALUES ('f00dfeed0000')"


@pytest.fixture
def scratch() -> Generator[Config, None, None]:
    """The Alembic configuration of an empty database of its own."""
    asyncio.run(_run(settings.database_url, DROP))
    asyncio.run(
        _run(settings.database_url, f'CREATE DATABASE "{SCRATCH_DATABASE}"')
    )
    yield alembic_config(
        make_url(settings.database_url)
        .set(database=SCRATCH_DATABASE)
        .render_as_string(hide_password=False)
    )
    asyncio.run(_run(settings.database_url, DROP))


def test_an_empty_database_is_upgraded_to_head(scratch: Config) -> None:
    upgrade(scratch)

    assert _version(scratch) == [
        ScriptDirectory.from_config(scratch).get_current_head()
    ]


def test_a_database_ahead_of_the_code_stays_as_it_is(scratch: Config) -> None:
    url = scratch.get_main_option("sqlalchemy.url", "")
    asyncio.run(
        _run(url, "CREATE TABLE alembic_version (version_num varchar(32))")
    )
    asyncio.run(_run(url, ADD_UNKNOWN_REVISION))

    upgrade(scratch)

    assert _version(scratch) == [UNKNOWN_REVISION]
    assert _tables(scratch) == ["alembic_version"]


def _version(config: Config) -> list[str]:
    """The revisions in the database's version table."""
    return _column(config, "SELECT version_num FROM alembic_version")


def _tables(config: Config) -> list[str]:
    """The names of the database's tables."""
    return _column(
        config,
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        " ORDER BY tablename",
    )


def _column(config: Config, query: str) -> list[str]:
    """The first column of a query's rows."""
    return asyncio.run(
        _scalars(config.get_main_option("sqlalchemy.url", ""), query)
    )


async def _scalars(url: str, query: str) -> list[str]:
    """Run a query on the database at a URL. Return its first column."""
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as connection:
        rows = (await connection.scalars(text(query))).all()
    await engine.dispose()
    return list(rows)


async def _run(url: str, statement: str) -> None:
    """Run one statement on the database at a URL, outside a transaction."""
    engine = create_async_engine(
        url, isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with engine.connect() as connection:
        await connection.execute(text(statement))
    await engine.dispose()
