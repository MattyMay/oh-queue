from datetime import datetime
from typing import Annotated, Self
from urllib.parse import urlsplit

import regex
from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    field_validator,
)

from app.core.ical import title_pattern
from app.schemas import endpoints
from app.schemas.link import LinkPublic
from app.schemas.response import ResponseSchema
from app.services.calendars import QueueCalendar

CALENDAR_HOSTS = frozenset({"calendar.google.com"})
"""The hosts a calendar feed may come from.

The server fetches the feed, so a host outside this list could point it at
the server's own network.
"""


class QueueCalendarUpdate(BaseModel):
    """The body that takes a queue's open times from a calendar."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    url: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=2000)
    ]
    """The calendar's secret address in iCal format.

    Google Calendar shows it in the calendar's settings, under "Integrate
    calendar". A response does not hold it, except a 422 response, which
    repeats the input to its sender.
    """
    pattern: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]
    """A regular expression that finds the titles of the events when the
    queue is open, in any letter case, such as "in-person".
    """

    @field_validator("url")
    @classmethod
    def _check_url(cls, url: str) -> str:
        """Refuse a URL that is not HTTPS on a calendar host."""
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in CALENDAR_HOSTS:
            msg = "url must be an https address on calendar.google.com"
            raise ValueError(msg)
        return url

    @field_validator("pattern")
    @classmethod
    def _check_pattern(cls, pattern: str) -> str:
        """Refuse a pattern that is not a regular expression."""
        try:
            title_pattern(pattern)
        except regex.error as error:
            msg = f"pattern is not a regular expression: {error}"
            raise ValueError(msg) from error
        return pattern

    def title_pattern(self) -> regex.Pattern[str]:
        """Return the compiled pattern."""
        return title_pattern(self.pattern)


class QueueCalendarLinksPublic(ResponseSchema):
    """The links of a queue's calendar.

    The calendar's actions are the queue's. Their links are in the queue's.
    """

    self: LinkPublic
    queue: LinkPublic


class QueueCalendarPublic(ResponseSchema):
    """The calendar a queue takes its open times from, without its URL."""

    queue_id: int
    pattern: str
    synced_at: datetime | None
    sync_error: str | None
    links: QueueCalendarLinksPublic

    @classmethod
    def of(cls, calendar: QueueCalendar) -> Self:
        """Build the public form of a queue's calendar."""
        return cls(
            queue_id=calendar.queue_id,
            pattern=calendar.pattern,
            synced_at=calendar.synced_at,
            sync_error=calendar.sync_error,
            links=QueueCalendarLinksPublic(
                self=endpoints.read_queue_calendar(queue_id=calendar.queue_id),
                queue=endpoints.read_queue(queue_id=calendar.queue_id),
            ),
        )
