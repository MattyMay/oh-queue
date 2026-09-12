"""Build iCalendar feeds for tests, by hand."""

from itertools import count

FEED_URL = "https://calendar.google.com/calendar/ical/x/private-y/basic.ics"
"""A feed address of the kind Google Calendar gives."""

_uids = count()


def feed(*events: str) -> bytes:
    """Return a calendar that holds events made with `event`."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//oh-queue tests//EN",
        *events,
        "END:VCALENDAR",
    ]
    return ("\r\n".join(lines) + "\r\n").encode()


def event(
    title: str,
    start: str,
    end: str,
    *extra: str,
    uid: str | None = None,
) -> str:
    """Return one event, in Detroit time unless a time ends in "Z".

    Args:
        title: The event's summary.
        start: When it starts, such as "20270104T150000".
        end: When it ends.
        extra: More property lines, such as "RRULE:FREQ=WEEKLY".
        uid: The event's UID. Each event gets its own when this is None.

    Returns:
        The event's lines.
    """
    return "\r\n".join(
        [
            "BEGIN:VEVENT",
            f"UID:{uid if uid is not None else next(_uids)}@test",
            "DTSTAMP:20261201T000000Z",
            f"SUMMARY:{title}",
            _time("DTSTART", start),
            _time("DTEND", end),
            *extra,
            "END:VEVENT",
        ]
    )


def _time(name: str, value: str) -> str:
    """Return a time property, in Detroit time unless it is in UTC."""
    if value.endswith("Z") or "T" not in value:
        kind = "" if "T" in value else ";VALUE=DATE"
        return f"{name}{kind}:{value}"
    return f"{name};TZID=America/Detroit:{value}"
