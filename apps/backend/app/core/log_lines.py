"""Canonical log lines: one JSON line for each unit of work.

See `docs/adr/0002-canonical-log-lines.md`.
"""

import enum
import json
import logging
import logging.config
import time
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Literal, Self, TypedDict, Unpack

from app.core.entries import EntryEventKind, Outcome
from app.core.roles import Role

LINE_LOGGER = "app.lines"
"""The logger that writes the canonical lines."""

type Kind = Literal["request", "stream", "job"]
"""What a line is about: an HTTP request, an event stream, or a job run."""

type StreamEnd = Literal["client_closed", "server_shutdown", "error"]
"""Why an event stream ended."""


class Fields(TypedDict, total=False):
    """Every field that code may add to a line, with its type.

    A line holds no other field. Add a field here before code adds it.
    """

    request_id: str
    method: str
    route: str | None
    status: int
    user_id: int | None
    superuser: bool | None
    role: Role | None
    course_id: int
    queue_id: int
    entry_id: int
    schedule_id: int
    member_id: int
    entry_event: EntryEventKind
    outcome: Outcome | None
    error: str
    stream_seconds: float
    events_sent: int
    end: StreamEnd
    job: str
    calendars: int
    calendars_failed: int
    failed_queue_ids: list[int]


FIELD_NAMES: frozenset[str] = Fields.__optional_keys__
"""The name of each field that a line may hold."""

_current: ContextVar["LogLine | None"] = ContextVar("log_line", default=None)


class LogLine:
    """The facts about one unit of work, written as one line when it ends."""

    @staticmethod
    def current() -> "LogLine":
        """Return the line of the work that runs now.

        Returns:
            The line that `as_current` set. With no such line, a line that
            keeps nothing and writes nothing.
        """
        line = _current.get()
        return _NO_LINE if line is None else line

    def __init__(self, kind: Kind, version: str) -> None:
        """Start the line, and the clock of the work.

        Args:
            kind: What the line is about.
            version: The deployed version of the app.
        """
        self._kind = kind
        self._version = version
        self._started_at = datetime.now(UTC)
        self._start = time.perf_counter()
        self._fields: dict[str, object] = {}
        self._db_queries = 0
        self._db_seconds = 0.0

    @contextmanager
    def as_current(self) -> Generator[Self]:
        """Make this line the one that `current` returns in the block.

        Yields:
            This line.
        """
        token = _current.set(self)
        try:
            yield self
        finally:
            _current.reset(token)

    def add(self, **fields: Unpack[Fields]) -> None:
        """Set fields of the line. A field set again takes the new value."""
        self._fields.update(fields)

    def add_named(self, name: str, value: int) -> None:
        """Set a field whose name is known only when the code runs.

        Args:
            name: The field, such as the name of a path parameter.
            value: Its value.

        Raises:
            KeyError: `Fields` does not declare the name.
        """
        if name not in FIELD_NAMES:
            msg = f"{name} is not a field of the log line. Add it to Fields."
            raise KeyError(msg)
        self._fields[name] = value

    def add_query(self, seconds: float) -> None:
        """Count one database query that took a number of seconds."""
        self._db_queries += 1
        self._db_seconds += seconds

    def write(self) -> None:
        """Write the line to the `app.lines` logger, at level INFO.

        The line holds `ts` (when the work started), `version`, `kind`,
        `duration_ms` (until now), `db_queries`, `db_ms`, and each field
        that was set. An enum value is written as its name.
        """
        line = {
            "ts": self._started_at.isoformat(),
            "version": self._version,
            "kind": self._kind,
            "duration_ms": _ms(time.perf_counter() - self._start),
            "db_queries": self._db_queries,
            "db_ms": _ms(self._db_seconds),
            **{
                name: value.name if isinstance(value, enum.Enum) else value
                for name, value in self._fields.items()
            },
        }
        logging.getLogger(LINE_LOGGER).info("line", extra={"line": line})


class _NoLine(LogLine):
    """The line of work that has no line. It keeps nothing."""

    def __init__(self) -> None:
        """Make the line. It has no kind, version, or clock."""

    def add(self, **fields: Unpack[Fields]) -> None:
        """Do nothing."""

    def add_named(self, name: str, value: int) -> None:
        """Do nothing."""

    def add_query(self, seconds: float) -> None:
        """Do nothing."""

    def write(self) -> None:
        """Do nothing."""


_NO_LINE = _NoLine()


@contextmanager
def job_line(job: str, version: str) -> Generator[LogLine]:
    """Hold the line of one run of a job, and write it when the run ends.

    The line is written also when the block raises.

    Args:
        job: The name of the job.
        version: The deployed version of the app.

    Yields:
        The line, which is the current one in the block.
    """
    line = LogLine("job", version)
    line.add(job=job)
    try:
        with line.as_current():
            yield line
    finally:
        line.write()


def configure_logging() -> None:
    """Write every log record to stdout as one JSON object, at INFO and up.

    The uvicorn access log is off: the canonical line of each request
    replaces it. Other uvicorn records, such as a traceback, go through the
    same handler.
    """
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"json": {"()": JsonFormatter}},
            "handlers": {
                "stdout": {
                    "class": "logging.StreamHandler",
                    "formatter": "json",
                    "stream": "ext://sys.stdout",
                }
            },
            "root": {"handlers": ["stdout"], "level": "INFO"},
            "loggers": {
                "uvicorn": {"handlers": [], "propagate": True},
                "uvicorn.error": {"handlers": [], "propagate": True},
                "uvicorn.access": {
                    "handlers": [],
                    "propagate": False,
                    "level": "WARNING",
                },
            },
        }
    )


class JsonFormatter(logging.Formatter):
    """Formats a record as one JSON object.

    A canonical line is written as it is. Any other record gets `ts`,
    `level`, `logger`, `message`, and `traceback` when it has one.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Return the record as one line of JSON."""
        line: object = getattr(record, "line", None)
        if isinstance(line, dict):
            return json.dumps(line)
        entry = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            entry["traceback"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def _ms(seconds: float) -> float:
    """Return a number of seconds in milliseconds, to a tenth."""
    return round(seconds * 1000, 1)
