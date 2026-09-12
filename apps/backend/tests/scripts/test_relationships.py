import importlib

import pytest
from sqlalchemy import ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.orm import relationship as orm_relationship  # noqa: TID251

from app.db.base import Base, relationship
from scripts.relationships import (
    ImplicitLoad,
    Lazy,
    loading_problems,
    relationships_in,
)


class Sample(DeclarativeBase):
    """A base for models that only these tests map."""


class Shelf(Sample):
    """A model with one relationship of each kind."""

    __tablename__ = "shelf"

    id: Mapped[int] = mapped_column(primary_key=True)
    books: Mapped[list["Book"]] = relationship(back_populates="shelf")
    plain_books: Mapped[list["Book"]] = orm_relationship(viewonly=True)


class Book(Sample):
    """A model whose relationship chooses its own strategy."""

    __tablename__ = "book"

    id: Mapped[int] = mapped_column(primary_key=True)
    shelf_id: Mapped[int] = mapped_column(ForeignKey("shelf.id"))
    shelf: Mapped[Shelf] = relationship(back_populates="books", lazy="joined")


def test_every_app_relationship_is_found() -> None:
    importlib.import_module("app.models")

    relationships = relationships_in(Base)

    assert relationships["Course.members"] == "raise"
    assert relationships["User.memberships"] == "raise"


def test_the_app_relationship_raises_unless_told_otherwise() -> None:
    relationships = relationships_in(Sample)

    assert relationships["Shelf.books"] == "raise"
    assert relationships["Book.shelf"] == "joined"


def test_a_plain_relationship_loads_implicitly() -> None:
    assert loading_problems(relationships_in(Sample)) == [
        ImplicitLoad("Shelf.plain_books", "select")
    ]


@pytest.mark.parametrize(
    "lazy",
    [
        "raise",
        "raise_on_sql",
        "joined",
        "selectin",
        "subquery",
        "immediate",
        "noload",
        "write_only",
        False,
        None,
    ],
)
def test_a_strategy_that_loads_explicitly(lazy: Lazy) -> None:
    assert loading_problems({"Model.attribute": lazy}) == []


@pytest.mark.parametrize("lazy", ["select", True, "dynamic"])
def test_a_strategy_that_loads_implicitly(lazy: Lazy) -> None:
    assert loading_problems({"Model.attribute": lazy}) == [
        ImplicitLoad("Model.attribute", lazy)
    ]


def test_problems_are_sorted_by_relationship() -> None:
    problems = loading_problems({"B.b": "select", "A.a": "dynamic"})

    assert [problem.relationship for problem in problems] == ["A.a", "B.b"]


def test_a_dynamic_message_names_write_only() -> None:
    message = str(ImplicitLoad("Queue.tickets", "dynamic"))

    assert "Queue.tickets" in message
    assert "write_only" in message


def test_a_select_message_names_the_app_relationship() -> None:
    message = str(ImplicitLoad("Queue.tickets", "select"))

    assert "Queue.tickets" in message
    assert "app/db/base.py" in message
