"""Paths to the app's resources, for links and `Location` headers."""

from typing import Annotated

from fastapi import Depends, Request, Response


class UrlBuilder:
    """Builds the paths of routes for the request being answered.

    A path has no scheme or host. Behind the proxy, the request names a host
    that only the compose network can reach.
    """

    def __init__(self, request: Request, response: Response) -> None:
        self._request = request
        self._response = response

    def path(self, route: str, **params: int) -> str:
        """Return the path of a route, with its parameters filled in.

        Args:
            route: The name of the route function.
            **params: The route's path parameters.

        Returns:
            The path, from the root of the app.
        """
        return str(self._request.app.url_path_for(route, **params))

    def locate(self, route: str, **params: int) -> None:
        """Set the response's `Location` header to the path of a route.

        Args:
            route: The name of the route function that reads the new
                resource.
            **params: The route's path parameters.
        """
        self._response.headers["Location"] = self.path(route, **params)


Urls = Annotated[UrlBuilder, Depends()]
