from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app.core.ical import events_between, title_pattern
from tests.ics import event, feed

DETROIT = ZoneInfo("America/Detroit")
JANUARY = (datetime(2027, 1, 1, tzinfo=UTC), datetime(2027, 1, 15, tzinfo=UTC))


def test_a_recurring_event_gives_its_occurrences() -> None:
    weekly = feed(
        event(
            "Office Hours",
            "20270104T150000",
            "20270104T160000",
            "RRULE:FREQ=WEEKLY;BYDAY=MO,WE",
            "EXDATE;TZID=America/Detroit:20270106T150000",
            uid="weekly",
        ),
        event(
            "Office Hours",
            "20270111T170000",
            "20270111T180000",
            "RECURRENCE-ID;TZID=America/Detroit:20270111T150000",
            uid="weekly",
        ),
    )

    events = events_between(weekly, *JANUARY, DETROIT)

    assert sorted((e.start, e.end) for e in events) == [
        (_utc(2027, 1, 4, 20), _utc(2027, 1, 4, 21)),
        (_utc(2027, 1, 11, 22), _utc(2027, 1, 11, 23)),
        (_utc(2027, 1, 13, 20), _utc(2027, 1, 13, 21)),
    ]


def test_an_event_gives_its_title() -> None:
    one = feed(
        event("Office Hours REMOTE", "20270104T150000", "20270104T160000")
    )

    [found] = events_between(one, *JANUARY, DETROIT)

    assert found.title == "Office Hours REMOTE"


def test_a_time_with_no_zone_is_in_the_given_zone() -> None:
    floating = feed(
        "\r\n".join(
            [
                "BEGIN:VEVENT",
                "UID:floating@test",
                "DTSTAMP:20261201T000000Z",
                "SUMMARY:Office Hours",
                "DTSTART:20270104T150000",
                "DTEND:20270104T160000",
                "END:VEVENT",
            ]
        )
    )

    [found] = events_between(floating, *JANUARY, DETROIT)

    assert found.start == _utc(2027, 1, 4, 20)


@pytest.mark.parametrize(
    "left_out",
    [
        event("All day", "20270105", "20270106"),
        event(
            "Cancelled",
            "20270105T150000",
            "20270105T160000",
            "STATUS:CANCELLED",
        ),
        event("No length", "20270105T150000", "20270105T150000"),
        event("Before", "20261220T150000", "20261220T160000"),
        event("After", "20270120T150000", "20270120T160000"),
    ],
)
def test_some_events_are_left_out(left_out: str) -> None:
    kept = event("Kept", "20270104T150000", "20270104T160000")

    events = events_between(feed(kept, left_out), *JANUARY, DETROIT)

    assert [e.title for e in events] == ["Kept"]


def test_an_event_that_started_before_the_window_is_in_it() -> None:
    ongoing = feed(event("Ongoing", "20261231T150000", "20270102T160000"))

    events = events_between(ongoing, *JANUARY, DETROIT)

    assert [e.title for e in events] == ["Ongoing"]


@pytest.mark.parametrize("text", [b"<html>Sign in</html>", b""])
def test_a_feed_that_is_not_icalendar_is_refused(text: bytes) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        events_between(text, *JANUARY, DETROIT)


@pytest.mark.parametrize(
    ("title", "found"),
    [
        ("Office Hours IN-PERSON", True),
        ("office hours in-person (Ari)", True),
        ("Office Hours REMOTE", False),
    ],
)
def test_a_title_pattern_finds_any_part_in_any_case(
    title: str, found: bool
) -> None:
    assert (title_pattern("in-person").search(title) is not None) == found


def _utc(year: int, month: int, day: int, hour: int) -> datetime:
    """Return an hour, in UTC."""
    return datetime(year, month, day, hour, tzinfo=UTC)
