"""Answers for the errors services raise, and for the errors of the app."""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response, status
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.api.request_lines import REQUEST_ID_HEADER
from app.core.log_lines import LogLine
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
    """Answer each error, and note its class on the request's log line.

    Each error in `STATUS_FOR_ERROR` gets its status, and a body that is
    an `HTTPError` that holds the error's message. An `HTTPException` and
    a validation error get FastAPI's usual answer. Any other error gets
    500, with the request's id in the `X-Request-ID` header.

    Args:
        app: The app to add the handlers to.
    """
    for error, code in STATUS_FOR_ERROR.items():
        app.add_exception_handler(error, _answer_with(code))
    app.exception_handler(HTTPException)(_answer_http_exception)
    app.exception_handler(RequestValidationError)(_answer_invalid_request)
    app.add_exception_handler(Exception, _answer_unexpected_error)


def _answer_with(
    code: int,
) -> Callable[[Request, Exception], Awaitable[Response]]:
    """Build a handler that answers with a status and the error's message."""

    async def answer(_request: Request, error: Exception) -> Response:
        LogLine.current().add(error=type(error).__name__)
        return error_response(code, str(error))

    return answer


async def _answer_http_exception(
    request: Request, error: HTTPException
) -> Response:
    """Note an `HTTPException`, and answer as FastAPI does."""
    LogLine.current().add(error=type(error).__name__)
    return await http_exception_handler(request, error)


async def _answer_invalid_request(
    request: Request, error: RequestValidationError
) -> Response:
    """Note a validation error, and answer as FastAPI does."""
    LogLine.current().add(error=type(error).__name__)
    return await request_validation_exception_handler(request, error)


async def _answer_unexpected_error(
    request: Request, _error: Exception
) -> Response:
    """Answer 500 with the request's id.

    The log line notes the error, which goes on to the server's log.
    """
    response = error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal Server Error"
    )
    response.headers[REQUEST_ID_HEADER] = request.state.request_id
    return response


def error_response(code: int, message: str) -> JSONResponse:
    """Build the answer for a refused request.

    Args:
        code: The status.
        message: Why the request was refused.

    Returns:
        A response whose body is an `HTTPError` that holds the message.
    """
    return JSONResponse({"detail": message}, status_code=code)
