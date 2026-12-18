from alembic.config import Config
from alembic.script import ScriptDirectory

from scripts.upgrade import upgrade
from tests.conftest import first_column, run_statement

UNKNOWN_REVISION = "f00dfeed0000"
ADD_UNKNOWN_REVISION = "INSERT INTO alembic_version VALUES ('f00dfeed0000')"


def test_an_empty_database_is_upgraded_to_head(scratch: Config) -> None:
    upgrade(scratch)

    assert _version(scratch) == [
        ScriptDirectory.from_config(scratch).get_current_head()
    ]


def test_a_database_ahead_of_the_code_stays_as_it_is(scratch: Config) -> None:
    url = scratch.get_main_option("sqlalchemy.url", "")
    run_statement(url, "CREATE TABLE alembic_version (version_num varchar(32))")
    run_statement(url, ADD_UNKNOWN_REVISION)

    upgrade(scratch)

    assert _version(scratch) == [UNKNOWN_REVISION]
    assert _tables(scratch) == ["alembic_version"]


def _version(config: Config) -> list[str]:
    """The revisions in the database's version table."""
    return first_column(config, "SELECT version_num FROM alembic_version")


def _tables(config: Config) -> list[str]:
    """The names of the database's tables."""
    return first_column(
        config,
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        " ORDER BY tablename",
    )
