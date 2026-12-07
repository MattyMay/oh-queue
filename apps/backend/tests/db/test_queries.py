import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.log_lines import LogLine
from tests.logs import capture_lines, only_line


async def test_each_query_counts_on_the_current_line(
    db: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    capture_lines(caplog)
    await db.execute(text("SELECT 1"))
    line = LogLine("request", "dev")

    with line.as_current():
        await db.execute(text("SELECT 1"))
        await db.execute(text("SELECT pg_sleep(0.01)"))
    line.write()

    written = only_line(caplog)
    assert written["db_queries"] == 2
    assert written["db_ms"] >= 10


async def test_a_query_that_fails_counts_too(
    db: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    capture_lines(caplog)
    await db.execute(text("SELECT 1"))
    line = LogLine("request", "dev")

    with line.as_current(), pytest.raises(DBAPIError):
        await db.execute(text("SELECT * FROM no_such_table"))
    line.write()

    assert only_line(caplog)["db_queries"] == 1
    await db.rollback()


async def test_a_query_outside_a_line_counts_on_no_line(
    db: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    capture_lines(caplog)
    line = LogLine("request", "dev")
    with line.as_current():
        pass

    await db.execute(text("SELECT 1"))
    line.write()

    assert only_line(caplog)["db_queries"] == 0
