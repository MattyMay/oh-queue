"""The canonical log line of each HTTP request."""

import asyncio
import re
import time
import uuid
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.sse import KEEPALIVE_COMMENT
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.log_lines import LogLine, StreamEnd, current

REQUEST_ID_HEADER = "X-Request-ID"

_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{1,64}")


class RequestLines:
    """ASGI middleware that writes the canonical line of each request.

    The line is the current one while the app runs, so code can add fields.
    The request's id comes from the `X-Request-ID` header, or is new when
    the header is missing or not a plain id. The response sends it back in
    that header, and `request.state.request_id` holds it.

    An event stream writes its request line when the response starts, and
    a `stream` line with the same id when the stream ends.
    """

    def __init__(self, app: ASGIApp, version: str) -> None:
        """Wrap an app.

        Args:
            app: The app.
            version: The deployed version of the app, for each line.
        """
        self._app = app
        self._version = version
        self._templates: dict[str, str] | None = None

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        """Run the app on a request, and write the request's line."""
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        request = _Request(scope, self._version, self._route_templates)
        with current(request.line):
            try:
                await self._app(
                    scope, request.receive(receive), request.send(send)
                )
            except asyncio.CancelledError:
                request.end("server_shutdown")
                raise
            except Exception as error:
                request.fail(error)
                raise
            finally:
                request.finish()

    def _route_templates(self, app: FastAPI) -> dict[str, str]:
        """Return the path template of each operation, by its id.

        An operation's id is the name of its route function.
        """
        if self._templates is None:
            self._templates = {
                operation["operationId"]: path
                for path, item in app.openapi()["paths"].items()
                for operation in item.values()
            }
        return self._templates


class _Request:
    """The line of one request, and of its stream if it has one."""

    def __init__(
        self,
        scope: Scope,
        version: str,
        route_templates: Callable[[FastAPI], dict[str, str]],
    ) -> None:
        self._scope = scope
        self._version = version
        self._route_templates = route_templates
        self.request_id = _request_id(Headers(scope=scope))
        scope.setdefault("state", {})["request_id"] = self.request_id
        self.line = LogLine("request", version)
        self.line.add(
            request_id=self.request_id,
            method=scope["method"],
            user_id=None,
            superuser=None,
        )
        self._stream: LogLine | None = None
        self._stream_start = 0.0
        self._events_sent = 0
        self._end: StreamEnd | None = None
        self._started = False

    def receive(self, receive: Receive) -> Receive:
        """Wrap `receive`, to hear when the client goes away."""

        async def wrapped() -> Message:
            message = await receive()
            if message["type"] == "http.disconnect":
                self.end("client_closed")
            return message

        return wrapped

    def send(self, send: Send) -> Send:
        """Wrap `send`, to add the id header and read the status."""

        async def wrapped(message: Message) -> None:
            if message["type"] == "http.response.start":
                self._started = True
                MutableHeaders(scope=message).append(
                    REQUEST_ID_HEADER, self.request_id
                )
                self.line.add(status=message["status"])
                if (
                    Headers(raw=message["headers"])
                    .get("content-type", "")
                    .startswith("text/event-stream")
                ):
                    self._start_stream()
            elif self._stream is not None:
                self._count(message)
            await send(message)

        return wrapped

    def _count(self, message: Message) -> None:
        """Count an event that the stream sends, and see if it ends.

        A stream that the app ends was ended by the server.
        """
        if message.get("body", b"") not in (b"", KEEPALIVE_COMMENT):
            self._events_sent += 1
        if not message.get("more_body", False):
            self.end("server_shutdown")

    def end(self, end: StreamEnd) -> None:
        """Note why the stream ended, unless a reason is already noted."""
        if self._end is None:
            self._end = end

    def fail(self, error: Exception) -> None:
        """Note an error that the app raised."""
        self.end("error")
        line = self._stream if self._stream is not None else self.line
        line.add(error=type(error).__name__)
        if not self._started:
            self.line.add(status=500)

    def finish(self) -> None:
        """Write the request's line, or the stream's line."""
        if self._stream is None:
            self._add_route()
            self.line.write()
            return
        self._stream.add(
            stream_seconds=round(time.perf_counter() - self._stream_start, 1),
            events_sent=self._events_sent,
            end=self._end or "server_shutdown",
        )
        self._stream.write()

    def _start_stream(self) -> None:
        """Write the request's line, and start the stream's line."""
        self._add_route()
        self.line.write()
        self._stream = LogLine("stream", self._version)
        self._stream.add(request_id=self.request_id)
        self._stream_start = time.perf_counter()

    def _add_route(self) -> None:
        """Add the route template and each path parameter to the line."""
        endpoint = self._scope.get("endpoint")
        templates = self._route_templates(self._scope["app"])
        self.line.add(route=templates.get(getattr(endpoint, "__name__", "")))
        params: dict[str, str] = self._scope.get("path_params", {})
        for name, value in params.items():
            if value.isdecimal():
                self.line.add_named(name, int(value))


def _request_id(headers: Headers) -> str:
    """Return the id that the request brings, or a new one."""
    given = headers.get(REQUEST_ID_HEADER, "")
    return given if _REQUEST_ID.fullmatch(given) else uuid.uuid4().hex
