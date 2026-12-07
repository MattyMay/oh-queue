"""Help tests read the canonical log lines that the code wrote."""

import json
import logging
from typing import Any

import pytest

from app.core.log_lines import LINE_LOGGER, JsonFormatter


def lines(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    """Return each canonical line that the test wrote, in order, as JSON."""
    formatter = JsonFormatter()
    return [
        json.loads(formatter.format(record))
        for record in caplog.records
        if record.name == LINE_LOGGER
    ]


def only_line(caplog: pytest.LogCaptureFixture) -> dict[str, Any]:
    """Return the one canonical line that the test wrote.

    Raises:
        AssertionError: The test wrote no line, or more than one.
    """
    written = lines(caplog)
    assert len(written) == 1, written
    return written[0]


def capture_lines(caplog: pytest.LogCaptureFixture) -> None:
    """Make `caplog` capture the canonical lines."""
    caplog.set_level(logging.INFO, logger=LINE_LOGGER)
