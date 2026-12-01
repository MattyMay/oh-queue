"""Check that each action has a rule of its own, checked in one place.

Each member of an `Action` enum must hold an `ActionRule`, and no two
members may hold the same rule object. Only `app/services/rules.py` calls a
rule's `check` or `allows`. Code elsewhere goes through `check_action`,
`allowed_actions`, or a `Guard`, so that every action is checked one way.

Usage:
    uv run python -m scripts.actions
"""

import ast
import importlib
import pkgutil
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

import app.services
from app.services.rules import Action, ActionRule

BACKEND = Path(__file__).resolve().parent.parent
RULES_MODULE = "app/services/rules.py"
RULE_METHODS = frozenset({"check", "allows"})


@dataclass(frozen=True)
class NotARule:
    """An action whose value is not an `ActionRule`.

    Attributes:
        action: The action, as `Enum.member`.
    """

    action: str

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        return (
            f"{self.action}: its value is not a rule. Give it a Rule from "
            f"app/services/rules.py, or an object with the same allows and "
            f"check methods."
        )


@dataclass(frozen=True)
class SharedRule:
    """An action that holds the rule object of another action.

    Attributes:
        alias: The action that the enum turns into an alias, as
            `Enum.member`.
        action: The action that holds the rule first, as `Enum.member`.
    """

    alias: str
    action: str

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        return (
            f"{self.alias}: it holds the same rule object as {self.action}, "
            f"so the enum makes it another name for that action. Give it a "
            f"rule of its own, even when the two rules say the same thing."
        )


@dataclass(frozen=True)
class DirectRuleCall:
    """A call to a rule's `check` or `allows` outside the rules module.

    Attributes:
        path: The file, relative to the backend.
        line: The line of the call.
        method: The method called.
    """

    path: str
    line: int
    method: str

    def __str__(self) -> str:
        """Explain the problem and how to fix it."""
        return (
            f"{self.path}:{self.line}: calls a rule's {self.method} "
            f"directly. Use check_action, allowed_actions, or a Guard from "
            f"app/services/rules.py, so that every action is checked one way."
        )


type Problem = NotARule | SharedRule | DirectRuleCall


def main() -> int:
    """Run the command. Return the process exit code."""
    problems: list[Problem] = [
        *rule_problems(action_enums()),
        *direct_rule_calls(sources_in(BACKEND / "app")),
    ]
    if problems:
        print("\n".join(map(str, problems)), file=sys.stderr)
        return 1
    return 0


def rule_problems(
    enums: Iterable[type[Action]],
) -> list[NotARule | SharedRule]:
    """Find each action without a rule of its own.

    Args:
        enums: The enums of actions.

    Returns:
        One entry for each action that holds no rule, or the rule of
        another action of its enum.
    """
    problems: list[NotARule | SharedRule] = []
    for enum in enums:
        for name, action in enum.__members__.items():
            qualified = f"{enum.__name__}.{name}"
            if action.name != name:
                problems.append(
                    SharedRule(qualified, f"{enum.__name__}.{action.name}")
                )
            elif not isinstance(action.value, ActionRule):
                problems.append(NotARule(qualified))
    return problems


def direct_rule_calls(sources: Mapping[str, str]) -> list[DirectRuleCall]:
    """Find each call to a rule's `check` or `allows` outside the rules module.

    A call is `<expression>.value.check(...)` or
    `<expression>.value.allows(...)`.

    Args:
        sources: The text of each file, by its path relative to the
            backend.

    Returns:
        One entry for each call, in the order of the files and lines.
    """
    calls = [
        call
        for path, source in sources.items()
        if path != RULES_MODULE
        for node in ast.walk(ast.parse(source, filename=path))
        if (call := _rule_call(path, node)) is not None
    ]
    return sorted(calls, key=lambda call: (call.path, call.line))


def action_enums() -> list[type[Action]]:
    """Import every service module, and return each enum of actions in them.

    Returns:
        Each subclass of `Action` that a module in `app.services` defines.
    """
    for module in pkgutil.iter_modules(app.services.__path__):
        importlib.import_module(f"app.services.{module.name}")
    return [
        enum
        for enum in _subclasses(Action)
        if enum.__module__.startswith("app.services.")
    ]


def sources_in(root: Path) -> dict[str, str]:
    """Return the text of each Python file under a directory.

    Args:
        root: The directory, inside the backend.

    Returns:
        The text of each file, by its path relative to the backend.
    """
    return {
        path.relative_to(BACKEND).as_posix(): path.read_text()
        for path in sorted(root.rglob("*.py"))
    }


def _rule_call(path: str, node: ast.AST) -> DirectRuleCall | None:
    """Return the call to a rule that a node makes, or None.

    Args:
        path: The file of the node, relative to the backend.
        node: The node.

    Returns:
        The call, when the node calls `<expression>.value.check` or
        `<expression>.value.allows`. Otherwise None.
    """
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in RULE_METHODS
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "value"
    ):
        return DirectRuleCall(path, node.lineno, node.func.attr)
    return None


def _subclasses(base: type[Action]) -> list[type[Action]]:
    """Return every subclass of a class, at any depth."""
    return [
        subclass
        for direct in base.__subclasses__()
        for subclass in (direct, *_subclasses(direct))
    ]


if __name__ == "__main__":
    raise SystemExit(main())
