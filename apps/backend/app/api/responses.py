"""Error answers a route declares in the schema, with `responses=`."""

from typing import Any

from fastapi import status

from app.schemas.error import HTTPError

UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {
        "model": HTTPError,
        "description": "Not signed in",
    },
}

FORBIDDEN: dict[int | str, dict[str, Any]] = {
    status.HTTP_403_FORBIDDEN: {
        "model": HTTPError,
        "description": (
            "Signed in, without the role the route needs; or a write sent "
            "from a page on another origin"
        ),
    },
}

NOT_FOUND: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {
        "model": HTTPError,
        "description": "No such resource",
    },
}

BAD_GATEWAY: dict[int | str, dict[str, Any]] = {
    status.HTTP_502_BAD_GATEWAY: {
        "model": HTTPError,
        "description": "A calendar feed could not be read",
    },
}

CONFLICT: dict[int | str, dict[str, Any]] = {
    status.HTTP_409_CONFLICT: {
        "model": HTTPError,
        "description": "Clashes with a resource that already exists",
    },
}

CREATED: dict[int | str, dict[str, Any]] = {
    status.HTTP_201_CREATED: {
        "headers": {
            "Location": {
                "description": "The path of the new resource",
                "schema": {"type": "string"},
            },
        },
    },
}
