import json
import logging
from datetime import datetime

import pytest

from app.core.entries import EntryEventKind, Outcome
from app.core.log_lines import (
    JsonFormatter,
    LogLine,
    configure_logging,
    job_line,
)
from app.core.roles import Role
from tests.logs import capture_lines, only_line


@pytest.fixture(autouse=True)
def _capture(caplog: pytest.LogCaptureFixture) -> None:
    capture_lines(caplog)


def test_a_line_holds_its_kind_its_version_and_its_fields(
    caplog: pytest.LogCaptureFixture,
) -> None:
    line = LogLine("request", "2026-12-01")
    line.add(queue_id=7, user_id=None)

    line.write()

    written = only_line(caplog)
    assert written["kind"] == "request"
    assert written["version"] == "2026-12-01"
    assert written["queue_id"] == 7
    assert written["user_id"] is None
    assert written["db_queries"] == 0
    assert datetime.fromisoformat(written["ts"]).utcoffset() is not None


def test_a_line_writes_an_enum_as_its_name(
    caplog: pytest.LogCaptureFixture,
) -> None:
    line = LogLine("request", "dev")
    line.add(
        role=Role.staff,
        entry_event=EntryEventKind.help_started,
        outcome=Outcome.not_found,
    )

    line.write()

    written = only_line(caplog)
    assert (written["role"], written["entry_event"], written["outcome"]) == (
        "staff",
        "help_started",
        "not_found",
    )


def test_a_field_set_again_takes_the_new_value(
    caplog: pytest.LogCaptureFixture,
) -> None:
    line = LogLine("request", "dev")
    line.add(status=200)
    line.add(status=500)

    line.write()

    assert only_line(caplog)["status"] == 500


def test_a_line_counts_its_queries_and_their_time(
    caplog: pytest.LogCaptureFixture,
) -> None:
    line = LogLine("request", "dev")
    line.add_query(0.002)
    line.add_query(0.0035)

    line.write()

    written = only_line(caplog)
    assert (written["db_queries"], written["db_ms"]) == (2, 5.5)


def test_a_field_named_at_run_time_must_be_declared() -> None:
    line = LogLine("request", "dev")

    with pytest.raises(KeyError, match="email"):
        line.add_named("email", 1)


def test_the_current_line_is_the_line_set_as_current(
    caplog: pytest.LogCaptureFixture,
) -> None:
    line = LogLine("request", "dev")

    with line.as_current():
        LogLine.current().add(entry_id=3)
    line.write()

    assert only_line(caplog)["entry_id"] == 3


def test_with_no_line_set_the_current_line_keeps_nothing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    LogLine.current().add(entry_id=3)
    LogLine.current().write()
    line = LogLine("request", "dev")

    with line.as_current():
        pass
    line.write()

    assert "entry_id" not in only_line(caplog)


def test_a_job_line_is_written_when_the_run_ends(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with job_line("sync_calendars", "dev"):
        LogLine.current().add(calendars=2)

    written = only_line(caplog)
    assert (written["kind"], written["job"], written["calendars"]) == (
        "job",
        "sync_calendars",
        2,
    )


def test_a_job_line_is_written_when_the_run_raises(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with pytest.raises(RuntimeError):
        _fail_a_run()

    assert only_line(caplog)["calendars"] == 1


def test_a_record_with_a_traceback_is_one_json_object() -> None:
    error = ValueError("boom")
    record = logging.LogRecord(
        "uvicorn.error",
        logging.ERROR,
        __file__,
        1,
        "Exception in ASGI application",
        None,
        (ValueError, error, error.__traceback__),
    )

    formatted = JsonFormatter().format(record)

    assert "\n" not in formatted
    entry = json.loads(formatted)
    assert entry["level"] == "ERROR"
    assert entry["logger"] == "uvicorn.error"
    assert "ValueError: boom" in entry["traceback"]


def test_the_uvicorn_access_log_is_off() -> None:
    configure_logging()

    assert not logging.getLogger("uvicorn.access").isEnabledFor(logging.INFO)


def _fail_a_run() -> None:
    """Run a job that adds a count to its line, then fails."""
    with job_line("sync_calendars", "dev"):
        LogLine.current().add(calendars=1)
        msg = "the job failed"
        raise RuntimeError(msg)
