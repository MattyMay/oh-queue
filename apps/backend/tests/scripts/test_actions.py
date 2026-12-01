import pytest

from app.services.entries import EntryAction
from app.services.queues import QueueAction
from app.services.rules import Action, Rule, is_admin, is_member
from scripts.actions import (
    DirectRuleCall,
    NotARule,
    SharedRule,
    action_enums,
    direct_rule_calls,
    rule_problems,
)

shared = Rule[None](who=is_admin)


class LampAction(Action):
    """Actions on a lamp, with every kind of problem a rule can have."""

    read = Rule[None](who=is_member)
    switch_on = shared
    switch_off = shared
    dim = "not a rule"


def test_every_app_action_enum_is_found() -> None:
    enums = action_enums()

    assert QueueAction in enums
    assert EntryAction in enums


def test_an_action_without_a_rule_of_its_own() -> None:
    assert rule_problems([LampAction]) == [
        SharedRule("LampAction.switch_off", "LampAction.switch_on"),
        NotARule("LampAction.dim"),
    ]


@pytest.mark.parametrize("method", ["check", "allows"])
def test_a_call_to_a_rule_outside_the_rules_module(method: str) -> None:
    source = f"x = 1\naction.value.{method}(actor, role, state)\n"

    assert direct_rule_calls({"app/services/lamps.py": source}) == [
        DirectRuleCall("app/services/lamps.py", 2, method)
    ]


def test_the_rules_module_calls_a_rule() -> None:
    source = "action.value.check(actor, role, state, action.name)\n"

    assert direct_rule_calls({"app/services/rules.py": source}) == []


def test_another_method_of_a_rule_is_not_a_rule_call() -> None:
    source = "action.value.where()\n"

    assert direct_rule_calls({"app/services/entries.py": source}) == []


def test_a_check_that_is_not_on_a_rule() -> None:
    source = "self._guard.check(actor, course_id, row, action)\n"

    assert direct_rule_calls({"app/services/lamps.py": source}) == []
