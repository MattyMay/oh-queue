import importlib

import pytest

from app.db.base import Base
from scripts.table_names import (
    NotModelName,
    NotSnakeCase,
    ReservedWord,
    snake_case,
    table_problems,
    tables_in,
)


def test_every_model_table_is_found() -> None:
    importlib.import_module("app.models")

    tables = tables_in(Base)

    assert tables["course_member"] == "CourseMember"
    assert tables["user_account"] == "User"


@pytest.mark.parametrize(
    ("table", "model"),
    [
        ("course", "Course"),
        ("course_member", "CourseMember"),
        ("http_error_log", "HTTPErrorLog"),
        ("user_account", "User"),
        ("order_line", None),
    ],
)
def test_names_that_follow_the_convention(
    table: str, model: str | None
) -> None:
    assert table_problems({table: model}) == []


@pytest.mark.parametrize(
    ("table", "model"),
    [
        ("courses", "Course"),
        ("course_members", "CourseMember"),
        ("member", "CourseMember"),
        ("account", "User"),
    ],
)
def test_a_table_not_named_after_its_model(table: str, model: str) -> None:
    assert table_problems({table: model}) == [NotModelName(table, model)]


@pytest.mark.parametrize(
    ("table", "model"),
    [("user", "User"), ("order", None), ("group", "Group")],
)
def test_a_reserved_word(table: str, model: str | None) -> None:
    assert table_problems({table: model}) == [ReservedWord(table)]


@pytest.mark.parametrize(
    "table", ["CourseMember", "course-member", "course__member", "_course"]
)
def test_a_name_not_in_snake_case(table: str) -> None:
    assert table_problems({table: None}) == [NotSnakeCase(table)]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("User", "user"),
        ("CourseMember", "course_member"),
        ("HTTPErrorLog", "http_error_log"),
        ("OfficeHours2Queue", "office_hours2_queue"),
    ],
)
def test_snake_case(name: str, expected: str) -> None:
    assert snake_case(name) == expected


def test_a_not_model_name_message_names_the_table_and_the_fix() -> None:
    problem = NotModelName("course_members", "CourseMember")
    message = str(problem)

    assert problem.expected == "course_member"
    assert "course_members" in message
    assert "CourseMember" in message


def test_a_reserved_model_name_message_names_the_prefix() -> None:
    message = str(NotModelName("account", "User"))

    assert "account" in message
    assert "user_" in message


def test_a_reserved_word_message_names_the_table() -> None:
    assert "order" in str(ReservedWord("order"))
