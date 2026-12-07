import time

from sqlalchemy import event
from sqlalchemy.engine import Connection, Engine, ExceptionContext
from sqlalchemy.engine.interfaces import DBAPICursor, ExecutionContext

from app.core.log_lines import LogLine

_STARTS = "log_line_query_starts"


def count_queries() -> None:
    """Count each query of every engine on the current log line, with its time.

    Running it again changes nothing.
    """
    for name, listener in (
        ("before_cursor_execute", _before),
        ("after_cursor_execute", _after),
        ("handle_error", _failed),
    ):
        if not event.contains(Engine, name, listener):
            event.listen(Engine, name, listener)


def _before(
    conn: Connection,
    _cursor: DBAPICursor,
    _statement: str,
    _parameters: object,
    _context: ExecutionContext | None,
    _executemany: bool,  # noqa: FBT001
) -> None:
    """Note when a query starts, on its connection."""
    _starts(conn).append(time.perf_counter())


def _after(
    conn: Connection,
    _cursor: DBAPICursor,
    _statement: str,
    _parameters: object,
    _context: ExecutionContext | None,
    _executemany: bool,  # noqa: FBT001
) -> None:
    """Count a query that ended, with the time since it started."""
    LogLine.current().add_query(time.perf_counter() - _starts(conn).pop())


def _failed(context: ExceptionContext) -> None:
    """Count a query that failed, with the time since it started."""
    if context.connection is not None and _starts(context.connection):
        LogLine.current().add_query(
            time.perf_counter() - _starts(context.connection).pop()
        )


def _starts(conn: Connection) -> list[float]:
    """Return the start times of the queries that run on a connection."""
    starts: list[float] = conn.info.setdefault(_STARTS, [])
    return starts
