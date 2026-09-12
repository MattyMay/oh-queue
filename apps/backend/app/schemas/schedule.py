from collections.abc import Iterable
from datetime import timedelta
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    NaiveDatetime,
    WithJsonSchema,
    model_validator,
)

from app.core.recurrence import Recurrence
from app.services.schedules import Schedule

WallTime = Annotated[
    NaiveDatetime,
    WithJsonSchema(
        {
            "type": "string",
            "pattern": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$",
            "examples": ["2027-01-04T15:00:00"],
        }
    ),
]
"""A date and time on a clock, with no zone, as "2027-01-04T15:00:00".

The OpenAPI "date-time" format needs an offset, so this type has its own
schema.
"""


class ScheduleBase(BaseModel):
    """When a queue opens, again and again, in its course's time zone."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    rule: str
    """An RFC 5545 RRULE, such as "FREQ=WEEKLY;BYDAY=MO,WE;COUNT=8".

    It must end, with UNTIL or COUNT. UNTIL is in wall time, with no "Z".
    """
    starts_at: WallTime
    """The first time, in wall time, with no zone."""
    duration: timedelta
    """How long each time lasts. It can run past midnight."""

    @model_validator(mode="after")
    def _check_recurrence(self) -> Self:
        """Refuse a recurrence that is not valid."""
        self.recurrence()
        return self

    def recurrence(self) -> Recurrence:
        """Return the recurrence the body gives."""
        return Recurrence(
            rule=self.rule, starts_at=self.starts_at, duration=self.duration
        )


class ScheduleCreate(ScheduleBase):
    """The body that adds a schedule to a queue."""


class ScheduleUpdate(ScheduleBase):
    """The body that gives a schedule a new recurrence."""


class SchedulePublic(BaseModel):
    """A schedule, as the API returns it."""

    id: int
    queue_id: int
    rule: str
    starts_at: WallTime
    duration: timedelta

    @classmethod
    def of(cls, schedule: Schedule) -> Self:
        """Build the public form of a schedule."""
        return cls(
            id=schedule.id,
            queue_id=schedule.queue_id,
            rule=schedule.rule,
            starts_at=schedule.starts_at,
            duration=schedule.duration,
        )


class SchedulesPublic(BaseModel):
    """The schedules of a queue."""

    data: list[SchedulePublic]

    @classmethod
    def of(cls, schedules: Iterable[Schedule]) -> Self:
        """Build the public form of schedules."""
        return cls(data=[SchedulePublic.of(schedule) for schedule in schedules])
