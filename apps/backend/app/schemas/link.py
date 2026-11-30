from typing import Literal, Protocol

from pydantic import BaseModel


class Paths(Protocol):
    """Builds the paths of the app's routes."""

    def path(self, route: str, **params: int) -> str:
        """Return the path of a route, with its parameters filled in."""
        ...


class LinkPublic(BaseModel):
    """A request the reader may send now."""

    href: str
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
