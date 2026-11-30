"""Who may take an action on a resource, and in which of its states."""

from collections.abc import Callable
from dataclasses import dataclass

from app.core.roles import Role
from app.services.access import Actor
from app.services.errors import (
    ConflictError,
    PermissionDeniedError,
    ServiceError,
)
from app.services.system import System


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule[S]:
    """Who may take an action on a resource, and in which states.

    `who` decides from the actor and their role in the resource's course.
    `when` decides from the resource's state. When `when` refuses, the
    action fails with `refusal`.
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


def is_member(_actor: Actor, role: Role | None) -> bool:
    """Tell whether the actor has any role in the course."""
    return role is not None


def is_student(_actor: Actor, role: Role | None) -> bool:
    """Tell whether the actor is a student of the course."""
    return role is Role.student


def is_admin(_actor: Actor, role: Role | None) -> bool:
    """Tell whether the actor is an admin of the course."""
    return role is Role.admin


def is_superuser(actor: Actor, _role: Role | None) -> bool:
    """Tell whether the actor is a super user, or the app itself."""
    return isinstance(actor, System) or actor.is_superuser
