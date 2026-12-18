import pytest
from alembic.config import Config

from alembic import command
from tests.conftest import first_column, run_statement

BEFORE = "41ed4d5cddb4"
REVISION = "d4e799928ecf"


def test_the_upgrade_stores_each_address_in_lowercase(scratch: Config) -> None:
    command.upgrade(scratch, BEFORE)
    _add_users(scratch, "Ada@School.Example", "bob@school.example")

    command.upgrade(scratch, REVISION)

    assert _addresses(scratch) == ["ada@school.example", "bob@school.example"]


def test_the_upgrade_refuses_one_address_in_two_cases(scratch: Config) -> None:
    command.upgrade(scratch, BEFORE)
    addresses = [
        "ada@school.example",
        "Bob@school.example",
        "ADA@school.example",
    ]
    _add_users(scratch, *addresses)

    with pytest.raises(RuntimeError, match=r"\b1, 3\b"):
        command.upgrade(scratch, REVISION)

    assert _addresses(scratch) == addresses
    assert first_column(scratch, "SELECT version_num FROM alembic_version") == [
        BEFORE
    ]


def _add_users(config: Config, *emails: str) -> None:
    """Add a user for each address, in order, as the old code stored it."""
    url = config.get_main_option("sqlalchemy.url", "")
    for email in emails:
        run_statement(
            url,
            "INSERT INTO user_account (email, first_name, last_name) "
            "VALUES (:email, '', '')",
            {"email": email},
        )


def _addresses(config: Config) -> list[str]:
    """The address of each user, in the order the users were added."""
    return first_column(config, "SELECT email FROM user_account ORDER BY id")
