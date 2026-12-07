from typing import Literal

from pydantic import ConfigDict

from app.schemas.response import ResponseSchema

Method = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]


class LinkPublic(ResponseSchema):
    """A request the reader may send now."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    href: str
    """The path of the request. It has no host, so it holds under any host
    that serves the app."""
    method: Method


class AllowedActions[A]:
    """The actions that one reader may take on one resource now.

    It gives each action's link, or null when the action is not allowed.
    """

    def __init__(self, actions: frozenset[A]) -> None:
        """Hold the actions that the reader may take."""
        self._actions = actions

    def link(self, action: A, link: LinkPublic) -> LinkPublic | None:
        """Return the link when the action is allowed, or else None."""
        return link if action in self._actions else None
