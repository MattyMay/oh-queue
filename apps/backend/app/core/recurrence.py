from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from itertools import islice
from zoneinfo import ZoneInfo

from dateutil.rrule import rrule, rrulestr

MAX_OCCURRENCES = 500
"""The most times one recurrence may happen."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Occurrence:
    """One time a recurrence happens.

    Attributes:
        day: The date it starts on, in wall time.
        start: When it starts.
        end: When it ends.
    """

    day: date
    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Recurrence:
    """A time that repeats, in wall time.

    Attributes:
        rule: An RFC 5545 RRULE, such as "FREQ=WEEKLY;BYDAY=MO,WE;COUNT=8".
            It must end, with UNTIL or COUNT, within `MAX_OCCURRENCES`.
        starts_at: The first time, in wall time, with no zone.
        duration: How long each time lasts. It is elapsed time, so it can
            run past midnight or across a change to daylight saving time.

    Raises:
        ValueError: A value is not valid.
    """

    rule: str
    starts_at: datetime
    duration: timedelta

    def __post_init__(self) -> None:
        """Refuse a recurrence that is not valid."""
        if self.starts_at.tzinfo is not None:
            msg = "starts_at must be wall time, with no zone"
            raise ValueError(msg)
        if self.duration <= timedelta(0):
            msg = "duration must be more than zero"
            raise ValueError(msg)
        if any(character.isspace() for character in self.rule):
            msg = "rule must be one RRULE, with no spaces"
            raise ValueError(msg)
        count = sum(1 for _ in islice(self._rrule(), MAX_OCCURRENCES + 1))
        if count == 0:
            msg = "rule never happens"
            raise ValueError(msg)
        if count > MAX_OCCURRENCES:
            msg = f"rule must end within {MAX_OCCURRENCES} occurrences"
            raise ValueError(msg)

    def occurrences(self, zone: ZoneInfo) -> list[Occurrence]:
        """Return each time the recurrence happens, in order.

        Args:
            zone: The time zone the wall times are in.

        Returns:
            The occurrences. Each one starts at the same wall time, also
            across a change to daylight saving time.
        """
        return [self._occurrence(wall, zone) for wall in self._rrule()]

    def _occurrence(self, wall: datetime, zone: ZoneInfo) -> Occurrence:
        """Place one wall time in a zone, and add the duration."""
        start = wall.replace(tzinfo=zone)
        end = (start.astimezone(UTC) + self.duration).astimezone(zone)
        return Occurrence(day=wall.date(), start=start, end=end)

    def _rrule(self) -> rrule:
        """Parse the rule, from `starts_at`."""
        parsed = rrulestr(self.rule, dtstart=self.starts_at)
        if not isinstance(parsed, rrule):
            msg = "rule must be one RRULE"
            raise ValueError(msg)  # noqa: TRY004
        return parsed
