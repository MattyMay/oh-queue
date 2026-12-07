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
from app.schemas import endpoints
from app.schemas.link import AllowedActions, LinkPublic
from app.schemas.response import ResponseSchema
from app.services.schedules import Schedule, ScheduleAction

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


class ScheduleLinksPublic(ResponseSchema):
    """The requests the reader may send about a schedule now.

    An action's link is null when the reader may not take it now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    queue: LinkPublic
    change: LinkPublic | None
    """Give the schedule a new recurrence. The body is a
    `ScheduleUpdate`."""
    delete: LinkPublic | None

    @classmethod
    def of(cls, schedule: Schedule) -> Self:
        """Build the links of a schedule, from what the reader may do."""
        allowed = AllowedActions(schedule.allowed_actions)
        schedule_id = schedule.id
        return cls(
            self=endpoints.read_queue_schedule(schedule_id=schedule_id),
            queue=endpoints.read_queue(queue_id=schedule.queue_id),
            change=allowed.link(
                ScheduleAction.change,
                endpoints.update_queue_schedule(schedule_id=schedule_id),
            ),
            delete=allowed.link(
                ScheduleAction.delete,
                endpoints.delete_queue_schedule(schedule_id=schedule_id),
            ),
        )


class SchedulePublic(ResponseSchema):
    """A schedule, as the API returns it."""

    id: int
    queue_id: int
    rule: str
    starts_at: WallTime
    duration: timedelta
    links: ScheduleLinksPublic

    @classmethod
    def of(cls, schedule: Schedule) -> Self:
        """Build the public form of a schedule."""
        return cls(
            id=schedule.id,
            queue_id=schedule.queue_id,
            rule=schedule.rule,
            starts_at=schedule.starts_at,
            duration=schedule.duration,
            links=ScheduleLinksPublic.of(schedule),
        )


class SchedulesLinksPublic(ResponseSchema):
    """The links of the schedules of a queue."""

    self: LinkPublic
    queue: LinkPublic


class SchedulesPublic(ResponseSchema):
    """The schedules of a queue."""

    data: list[SchedulePublic]
    links: SchedulesLinksPublic

    @classmethod
    def of(cls, schedules: Iterable[Schedule], queue_id: int) -> Self:
        """Build the public form of the schedules of a queue."""
        return cls(
            data=[SchedulePublic.of(schedule) for schedule in schedules],
            links=SchedulesLinksPublic(
                self=endpoints.list_queue_schedules(queue_id=queue_id),
                queue=endpoints.read_queue(queue_id=queue_id),
            ),
        )
