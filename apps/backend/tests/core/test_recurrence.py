from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.core.recurrence import Recurrence

DETROIT = ZoneInfo("America/Detroit")
HOUR = timedelta(hours=1)


def test_the_occurrences_follow_the_rule() -> None:
    recurrence = Recurrence(
        rule="FREQ=WEEKLY;BYDAY=MO,WE;COUNT=3",
        starts_at=_wall(2027, 1, 4, 15),
        duration=HOUR,
    )

    assert [
        (o.day, o.start, o.end) for o in recurrence.occurrences(DETROIT)
    ] == [
        (date(2027, 1, 4), _utc(2027, 1, 4, 20), _utc(2027, 1, 4, 21)),
        (date(2027, 1, 6), _utc(2027, 1, 6, 20), _utc(2027, 1, 6, 21)),
        (date(2027, 1, 11), _utc(2027, 1, 11, 20), _utc(2027, 1, 11, 21)),
    ]


def test_an_occurrence_keeps_its_wall_time_across_daylight_saving() -> None:
    recurrence = Recurrence(
        rule="FREQ=WEEKLY;COUNT=2",
        starts_at=_wall(2026, 10, 26, 15),
        duration=HOUR,
    )

    assert [o.start for o in recurrence.occurrences(DETROIT)] == [
        _utc(2026, 10, 26, 19),
        _utc(2026, 11, 2, 20),
    ]


def test_an_occurrence_can_run_past_midnight() -> None:
    recurrence = Recurrence(
        rule="FREQ=DAILY;COUNT=1",
        starts_at=_wall(2027, 1, 4, 23),
        duration=2 * HOUR,
    )

    [occurrence] = recurrence.occurrences(DETROIT)

    assert occurrence.day == date(2027, 1, 4)
    assert occurrence.end == _utc(2027, 1, 5, 6)


def test_the_duration_is_elapsed_time() -> None:
    recurrence = Recurrence(
        rule="FREQ=DAILY;COUNT=1",
        starts_at=_wall(2027, 3, 14, 1),
        duration=2 * HOUR,
    )

    [occurrence] = recurrence.occurrences(DETROIT)

    assert occurrence.end == _utc(2027, 3, 14, 8)


def test_a_recurrence_can_happen_the_most_times() -> None:
    recurrence = Recurrence(
        rule="FREQ=DAILY;COUNT=500",
        starts_at=_wall(2027, 1, 4, 15),
        duration=HOUR,
    )

    assert len(recurrence.occurrences(DETROIT)) == 500


@pytest.mark.parametrize(
    "change",
    [
        {"rule": "FREQ=WEEKLY"},
        {"rule": "FREQ=DAILY;COUNT=501"},
        {"rule": "FREQ=DAILY;COUNT=0"},
        {"rule": "FREQ=SOMETIMES;COUNT=1"},
        {"rule": ""},
        {"rule": "FREQ=DAILY;UNTIL=20270201T000000Z"},
        {"rule": "FREQ=DAILY;COUNT=2 EXDATE:20270105T150000"},
        {"rule": "EXDATE:20270105T150000"},
        {"starts_at": datetime(2027, 1, 4, 15, tzinfo=DETROIT)},
        {"duration": timedelta(0)},
        {"duration": -HOUR},
    ],
)
def test_a_recurrence_refuses_a_value_that_is_not_valid(
    change: dict[str, Any],
) -> None:
    values: dict[str, Any] = {
        "rule": "FREQ=DAILY;COUNT=2",
        "starts_at": _wall(2027, 1, 4, 15),
        "duration": HOUR,
    }

    with pytest.raises(ValueError):  # noqa: PT011
        Recurrence(**{**values, **change})


def _wall(year: int, month: int, day: int, hour: int) -> datetime:
    """Return an hour in wall time, with no zone."""
    return datetime(year, month, day, hour)  # noqa: DTZ001


def _utc(year: int, month: int, day: int, hour: int) -> datetime:
    """Return an hour, in UTC."""
    return datetime(year, month, day, hour, tzinfo=UTC)
