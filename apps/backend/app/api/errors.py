"""Answers for the errors services raise."""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse

from app.services.errors import (
    CalendarSyncError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ServiceError,
)

STATUS_FOR_ERROR: dict[type[ServiceError], int] = {
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    CalendarSyncError: status.HTTP_502_BAD_GATEWAY,
}


def add_error_handlers(app: FastAPI) -> None:
    """Answer each error in `STATUS_FOR_ERROR` with its status.

    The body is an `HTTPError` that holds the error's message.

    Args:
        app: The app to add the handlers to.
    """
    for error, code in STATUS_FOR_ERROR.items():
        app.add_exception_handler(error, _answer_with(code))


def _answer_with(
    code: int,
) -> Callable[[Request, Exception], Awaitable[Response]]:
    """Build a handler that answers with a status and the error's message."""

    async def answer(_request: Request, error: Exception) -> Response:
        return error_response(code, str(error))

    return answer


def error_response(code: int, message: str) -> JSONResponse:
    """Build the answer for a refused request.

    Args:
        code: The status.
        message: Why the request was refused.

    Returns:
        A response whose body is an `HTTPError` that holds the message.
    """
    return JSONResponse({"detail": message}, status_code=code)
