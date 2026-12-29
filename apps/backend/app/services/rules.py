"""Who may take an action on a resource, and in which of its states."""

import enum
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from app.core.log_lines import LogLine
from app.core.roles import Role
from app.services.access import AccessService, Actor
from app.services.errors import (
    ConflictError,
    PermissionDeniedError,
    ServiceError,
)
from app.services.system import System


class Action(enum.Enum):
    """The base of each resource's enum of actions.

    Each member's value is its `ActionRule`: who may take the action, and
    in which states of the resource. Give each member a rule of its own:
    two members with the same rule object are one member.
    """

    def __repr__(self) -> str:
        """Name the action with its enum, such as `QueueAction.join`."""
        return f"{type(self).__name__}.{self.name}"


@runtime_checkable
class ActionRule[State](Protocol):
    """Who may take an action on a resource, and in which states."""

    def allows(self, actor: Actor, role: Role | None, state: State) -> bool:
        """Tell whether the actor may take the action in this state."""
        ...

    def check(
        self, actor: Actor, role: Role | None, state: State, action: str
    ) -> None:
        """Refuse an actor or a state that the rule does not allow.

        Args:
            actor: Who asks.
            role: The actor's role in the resource's course, if any.
            state: The resource's state now.
            action: The action's name, for the error's message.

        Raises:
            PermissionDeniedError: The rule refuses the actor.
            ServiceError: The rule refuses the state.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class Rule[S]:
    """Who may take an action on a resource, and in which states.

    `who` decides from the actor and their role in the resource's course.
    `when` decides from the resource's state. When `when` refuses, the
    action fails with `refusal`.

    Two rules are equal only when they are the same object. Then two
    actions with the same rule stay two members of their enum.
    """

    who: Callable[[Actor, Role | None], bool]
    when: Callable[[S], bool] = lambda _state: True
    refusal: type[ServiceError] = ConflictError

    def allows(self, actor: Actor, role: Role | None, state: S) -> bool:
        """Tell whether the actor may take the action in this state."""
        return self.who(actor, role) and self.when(state)

    def check(
        self, actor: Actor, role: Role | None, state: S, action: str
    ) -> None:
        """Refuse an actor or a state that the rule does not allow.

        Args:
            actor: Who asks.
            role: The actor's role in the resource's course, if any.
            state: The resource's state now.
            action: The action's name, for the error's message.

        Raises:
            PermissionDeniedError: `who` refuses the actor.
            ServiceError: `when` refuses the state. The type is `refusal`.
        """
        if not self.who(actor, role):
            msg = f"You may not {action}"
            raise PermissionDeniedError(msg)
        if not self.when(state):
            msg = f"The resource is not in a state that allows {action}"
            raise self.refusal(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class Permission[ResourceAction: Action]:
    """An actor's role in a course, and what they may do to a resource now."""

    role: Role | None
    allowed_actions: frozenset[ResourceAction]


type StatesOf[Row, State] = Callable[
    [Actor, Role | None, Sequence[Row]], Awaitable[Sequence[State]]
]
"""Return the state of each row that the rules decide from, in order."""


class Guard[Row, State, ResourceAction: Action]:
    """Checks the actions on one kind of resource, by their rules."""

    def __init__(
        self,
        access: AccessService,
        action_enum: type[ResourceAction],
        states_of: StatesOf[Row, State],
    ) -> None:
        """Hold the enum of actions, and how to find the rows' states.

        Args:
            access: Gives the actor's role in a course.
            action_enum: The resource's enum of actions.
            states_of: Returns the state of each row, for an actor with a
                role.
        """
        self._access = access
        self._action_enum = action_enum
        self._states_of = states_of

    async def check(
        self, actor: Actor, course_id: int, row: Row, action: ResourceAction
    ) -> Permission[ResourceAction]:
        """Refuse the action when its rule does not allow it.

        The course and the actor's role in it go on the log line.

        Args:
            actor: Who asks.
            course_id: The course of the resource.
            row: The resource.
            action: What the actor is about to do to the resource.

        Returns:
            The actor's role, and every action they may take now.

        Raises:
            PermissionDeniedError: The rule refuses the actor.
            ServiceError: The rule refuses the state. The type is the
                rule's `refusal`.
        """
        role = await self._access.role_in(actor, course_id)
        LogLine.current().add(course_id=course_id, role=role)
        states = await self._states_of(actor, role, [row])
        state = states[0]
        check_action(action, actor, role, state)
        return Permission(
            role=role,
            allowed_actions=allowed_actions(
                self._action_enum, actor, role, state
            ),
        )

    async def allowed_actions(
        self, actor: Actor, role: Role | None, row: Row
    ) -> frozenset[ResourceAction]:
        """Return what the actor may do to one row now.

        Args:
            actor: Who asks.
            role: The actor's role in the row's course, if any.
            row: The resource.
        """
        allowed_actions_per_row = await self.allowed_actions_per_row(
            actor, role, [row]
        )
        return allowed_actions_per_row[0]

    async def allowed_actions_per_row(
        self, actor: Actor, role: Role | None, rows: Sequence[Row]
    ) -> list[frozenset[ResourceAction]]:
        """Return what the actor may do to each row now, in order.

        Args:
            actor: Who asks.
            role: The actor's role in the rows' course, if any.
            rows: The resources, all in one course.
        """
        states = await self._states_of(actor, role, rows)
        return [
            allowed_actions(self._action_enum, actor, role, state)
            for state in states
        ]


def allowed_actions[ResourceAction: Action](
    action_enum: type[ResourceAction],
    actor: Actor,
    role: Role | None,
    state: object,
) -> frozenset[ResourceAction]:
    """Return the actions whose rules allow the actor in the state.

    Args:
        action_enum: The resource's enum of actions.
        actor: Who asks.
        role: The actor's role in the resource's course, if any.
        state: The state of the resource that the rules decide from.
    """
    return frozenset(
        action
        for action in action_enum
        if action.value.allows(actor, role, state)
    )


def check_action(
    action: Action, actor: Actor, role: Role | None, state: object
) -> None:
    """Refuse the action when its rule does not allow the actor and state.

    Args:
        action: What the actor is about to do.
        actor: Who asks.
        role: The actor's role in the resource's course, if any.
        state: The state of the resource that the rule decides from.

    Raises:
        PermissionDeniedError: The rule refuses the actor.
        ServiceError: The rule refuses the state.
    """
    action.value.check(actor, role, state, action.name)


async def no_state[Row](
    _actor: Actor, _role: Role | None, rows: Sequence[Row]
) -> list[None]:
    """Return no state for each row, for rules that decide from the actor."""
    return [None] * len(rows)


def is_member(_actor: Actor, role: Role | None) -> bool:
    """Tell whether the actor has any role in the course."""
    return role is not None


def is_student(_actor: Actor, role: Role | None) -> bool:
    """Tell whether the actor is a student of the course."""
    return role is Role.student


def is_staff(_actor: Actor, role: Role | None) -> bool:
    """Tell whether the actor is staff or an admin of the course."""
    return role is not None and role.includes(Role.staff)


def is_admin(_actor: Actor, role: Role | None) -> bool:
    """Tell whether the actor is an admin of the course."""
    return role is Role.admin


def is_superuser(actor: Actor, _role: Role | None) -> bool:
    """Tell whether the actor is a super user, or the app itself."""
    return isinstance(actor, System) or actor.is_superuser
