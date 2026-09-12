"""Read the events of an iCalendar feed.

The iCalendar libraries hand back loosely typed components. This module is
the one place that reads them, and it hands the rest of the app typed
events.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import recurring_ical_events  # pyright: ignore[reportMissingTypeStubs]
from icalendar import Calendar, Component


def title_pattern(text: str) -> re.Pattern[str]:
    """Compile a pattern that finds event titles, in any letter case.

    Args:
        text: A Python regular expression. It may match any part of a title.

    Returns:
        The compiled pattern.

    Raises:
        re.error: The text is not a regular expression.
    """
    return re.compile(text, re.IGNORECASE)


@dataclass(frozen=True, slots=True, kw_only=True)
class CalendarEvent:
    """One occurrence of an event, with a time zone.

    Attributes:
        title: The event's summary.
        start: When it starts.
        end: When it ends.
    """

    title: str
    start: datetime
    end: datetime


def events_between(
    feed: bytes, start: datetime, end: datetime, zone: ZoneInfo
) -> list[CalendarEvent]:
    """Return the timed events of a feed that overlap a window.

    A recurring event gives one event for each occurrence, without the
    occurrences the feed removes or moves elsewhere. All-day events,
    cancelled events, and events that do not last are left out.

    Args:
        feed: The iCalendar text.
        start: The start of the window.
        end: The end of the window.
        zone: The time zone of a time that has none in the feed.

    Returns:
        The events, in no set order.

    Raises:
        ValueError: The feed is not iCalendar.
    """
    calendar = Calendar.from_ical(feed)
    components = recurring_ical_events.of(calendar).between(start, end)
    events = (_event(component, zone) for component in components)
    return [event for event in events if event is not None]


def _event(component: Component, zone: ZoneInfo) -> CalendarEvent | None:
    """Return a component as an event, or None when it is left out."""
    if str(component.get("STATUS", "")).upper() == "CANCELLED":
        return None
    start = component.get("DTSTART").dt
    end = component.get("DTEND").dt
    if not isinstance(start, datetime) or not isinstance(end, datetime):
        return None
    event = CalendarEvent(
        title=str(component.get("SUMMARY", "")),
        start=_with_zone(start, zone),
        end=_with_zone(end, zone),
    )
    return event if event.start < event.end else None


def _with_zone(time: datetime, zone: ZoneInfo) -> datetime:
    """Read a time with no zone in `zone`."""
    return time if time.tzinfo is not None else time.replace(tzinfo=zone)
