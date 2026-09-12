"""Check table names against the naming convention.

A model's table takes the model's name in snake_case: `CourseMember` maps
to `course_member`. Model names are singular, so table names are too. When
that name is a word Postgres reserves, the table adds a word after it, such
as `user_account` for `User`. A table without a model must be in snake_case
and must not be a reserved word.

Usage:
    uv run python -m scripts.table_names
"""

import importlib
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy.dialects.postgresql.base import RESERVED_WORDS
from sqlalchemy.orm import DeclarativeBase

from app.db.base import Base

SNAKE_CASE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
WORD_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
CONVENTION = "See 'Models and migrations' in apps/backend/AGENTS.md."


@dataclass(frozen=True)
class NotSnakeCase:
    """A table name that is not in snake_case.

    Attributes:
        table: The table name.
    """

    table: str

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        return f"{self.table}: name the table in snake_case."


@dataclass(frozen=True)
class ReservedWord:
    """A table name that Postgres reserves.

    Attributes:
        table: The table name.
    """

    table: str

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        return (
            f"{self.table}: Postgres reserves this word, so raw SQL that does "
            f"not quote it reads something else. Add a word after it, such "
            f"as {self.table}_account."
        )


@dataclass(frozen=True)
class NotModelName:
    """A model's table whose name does not come from the model's name.

    Attributes:
        table: The table name.
        model: The name of the model class that maps the table.
    """

    table: str
    model: str

    @property
    def expected(self) -> str:
        """The model's name in snake_case."""
        return snake_case(self.model)

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        if self.expected in RESERVED_WORDS:
            return (
                f"{self.table}: start the table for {self.model} with "
                f"{self.expected}_, because Postgres reserves {self.expected}."
            )
        return (
            f"{self.table}: the table for {self.model} must be "
            f"{self.expected}, the model's name in snake_case."
        )


type Problem = NotSnakeCase | ReservedWord | NotModelName


def main() -> int:
    """Run the command. Return the process exit code."""
    importlib.import_module("app.models")
    problems = table_problems(tables_in(Base))
    if problems:
        print("\n".join([*map(str, problems), CONVENTION]), file=sys.stderr)
        return 1
    return 0


def table_problems(tables: Mapping[str, str | None]) -> list[Problem]:
    """Find each way the table names break the convention.

    Args:
        tables: Each table name, with the name of the model class that maps
            it, or `None` for a table without a model.

    Returns:
        At most one entry per table, sorted by its message.
    """
    problems: list[Problem] = []
    for table, model in tables.items():
        if not SNAKE_CASE.fullmatch(table):
            problems.append(NotSnakeCase(table))
        elif table in RESERVED_WORDS:
            problems.append(ReservedWord(table))
        elif model is not None and not _named_after(table, model):
            problems.append(NotModelName(table, model))
    return sorted(problems, key=str)


def tables_in(base: type[DeclarativeBase]) -> dict[str, str | None]:
    """Return each table the models know, with its model's class name.

    Args:
        base: The declarative base the models subclass.

    Returns:
        Each table name, with the name of the model class that maps it, or
        `None` for a table without a model.
    """
    models = {
        mapper.local_table: mapper.class_.__name__
        for mapper in base.registry.mappers
    }
    return {
        name: models.get(table) for name, table in base.metadata.tables.items()
    }


def snake_case(name: str) -> str:
    """Return a class name in snake_case: `HTTPError` becomes `http_error`."""
    return WORD_BOUNDARY.sub("_", name).lower()


def _named_after(table: str, model: str) -> bool:
    """Tell if a table name comes from its model's name."""
    expected = snake_case(model)
    if expected in RESERVED_WORDS:
        return table.startswith(f"{expected}_")
    return table == expected


if __name__ == "__main__":
    raise SystemExit(main())
