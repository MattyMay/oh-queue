from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict


class Paths(Protocol):
    """Builds the paths of the app's routes."""

    def path(self, route: str, **params: int) -> str:
        """Return the path of a route, with its parameters filled in."""
        ...


Method = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]


class LinkPublic(BaseModel):
    """A request the reader may send now."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    href: str
    """The path of the request. It has no host, so it holds under any host
    that serves the app."""
    method: Method


def link(paths: Paths, route: str, **params: int) -> LinkPublic:
    """Return the link that reads a resource.

    Args:
        paths: Builds the path.
        route: The name of the route function that reads it.
        **params: The route's path parameters.

    Returns:
        A `GET` link.
    """
    return LinkPublic(href=paths.path(route, **params), method="GET")


def offer[A](
    paths: Paths,
    actions: frozenset[A],
    action: A,
    route: tuple[str, Method],
    **params: int,
) -> LinkPublic | None:
    """Return the link that takes an action, when the reader may take it.

    Args:
        paths: Builds the path.
        actions: What the reader may do now.
        action: The action to link to.
        route: The name of the route function that takes the action, and
            its method.
        **params: The route's path parameters.

    Returns:
        The link, or None when `action` is not in `actions`.
    """
    if action not in actions:
        return None
    name, method = route
    return LinkPublic(href=paths.path(name, **params), method=method)
