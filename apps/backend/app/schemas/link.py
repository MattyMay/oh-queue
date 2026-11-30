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
