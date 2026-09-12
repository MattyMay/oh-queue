"""Check that no relationship loads itself when code reads it.

An async session cannot run SQL when code reads an attribute. A relationship
with `lazy="select"` (the SQLAlchemy default) or `lazy="dynamic"` tries to,
and fails far from the query that should have loaded it. Declare each
relationship with `relationship` from `app/db/base.py`, and load it in the
query.

Usage:
    uv run python -m scripts.relationships
"""

import importlib
import sys
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy.orm import DeclarativeBase

from app.db.base import Base

type Lazy = str | bool | None

IMPLICIT_LOADS: frozenset[Lazy] = frozenset({"select", True, "dynamic"})
CONVENTION = "See 'Models and migrations' in apps/backend/AGENTS.md."


@dataclass(frozen=True)
class ImplicitLoad:
    """A relationship that runs SQL when code reads it.

    Attributes:
        relationship: The relationship, as `Model.attribute`.
        lazy: The relationship's `lazy` argument.
    """

    relationship: str
    lazy: Lazy

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        if self.lazy == "dynamic":
            return (
                f"{self.relationship}: lazy='dynamic' runs SQL when code "
                f"reads it. Use lazy='write_only', and read it with a query."
            )
        return (
            f"{self.relationship}: lazy={self.lazy!r} runs SQL when code "
            f"reads it. Declare it with relationship from app/db/base.py, "
            f"and load it in the query with selectinload or joinedload."
        )


def main() -> int:
    """Run the command. Return the process exit code."""
    importlib.import_module("app.models")
    problems = loading_problems(relationships_in(Base))
    if problems:
        print("\n".join([*map(str, problems), CONVENTION]), file=sys.stderr)
        return 1
    return 0


def loading_problems(relationships: Mapping[str, Lazy]) -> list[ImplicitLoad]:
    """Find each relationship that runs SQL when code reads it.

    Args:
        relationships: Each relationship, as `Model.attribute`, with its
            `lazy` argument.

    Returns:
        One entry per such relationship, sorted by its name.
    """
    return sorted(
        (
            ImplicitLoad(name, lazy)
            for name, lazy in relationships.items()
            if lazy in IMPLICIT_LOADS
        ),
        key=lambda problem: problem.relationship,
    )


def relationships_in(base: type[DeclarativeBase]) -> dict[str, Lazy]:
    """Return each relationship the models declare, with its `lazy` argument.

    Args:
        base: The declarative base the models subclass.

    Returns:
        Each relationship, as `Model.attribute`, with its `lazy` argument.
    """
    return {
        f"{mapper.class_.__name__}.{relationship.key}": relationship.lazy
        for mapper in base.registry.mappers
        for relationship in mapper.relationships
    }


if __name__ == "__main__":
    raise SystemExit(main())
