from collections.abc import Iterable
from datetime import timedelta
from typing import Annotated, Self, assert_never

from pydantic import (
    BaseModel,
    ConfigDict,
    NaiveDatetime,
    WithJsonSchema,
    model_validator,
)

from app.core.recurrence import Recurrence
from app.schemas.link import LinkPublic, Method, Paths, link, offer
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


class ScheduleLinksPublic(BaseModel):
    """The requests the reader may send about a schedule now.

    There is one link for each `ScheduleAction`, with the action's name. It
    is null when the reader may not take the action now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    queue: LinkPublic
    change: LinkPublic | None
    """Give the schedule a new recurrence. The body is a
    `ScheduleUpdate`."""
    delete: LinkPublic | None

    @classmethod
    def of(cls, schedule: Schedule, paths: Paths) -> Self:
        """Build the links of a schedule, from what the reader may do."""

        def to(action: ScheduleAction) -> LinkPublic | None:
            return offer(
                paths,
                schedule.actions,
                action,
                _schedule_route(action),
                schedule_id=schedule.id,
            )

        return cls(
            self=link(paths, "read_queue_schedule", schedule_id=schedule.id),
            queue=link(paths, "read_queue", queue_id=schedule.queue_id),
            change=to(ScheduleAction.change),
            delete=to(ScheduleAction.delete),
        )


def _schedule_route(action: ScheduleAction) -> tuple[str, Method]:
    """Return the name and the method of the route that takes an action."""
    match action:
        case ScheduleAction.change:
            route = "update_queue_schedule", "PUT"
        case ScheduleAction.delete:
            route = "delete_queue_schedule", "DELETE"
        case _:
            assert_never(action)
    return route


class SchedulePublic(BaseModel):
    """A schedule, as the API returns it."""

    id: int
    queue_id: int
    rule: str
    starts_at: WallTime
    duration: timedelta
    links: ScheduleLinksPublic

    @classmethod
    def of(cls, schedule: Schedule, paths: Paths) -> Self:
        """Build the public form of a schedule."""
        return cls(
            id=schedule.id,
            queue_id=schedule.queue_id,
            rule=schedule.rule,
            starts_at=schedule.starts_at,
            duration=schedule.duration,
            links=ScheduleLinksPublic.of(schedule, paths),
        )


class SchedulesLinksPublic(BaseModel):
    """The links of the schedules of a queue."""

    self: LinkPublic
    queue: LinkPublic


class SchedulesPublic(BaseModel):
    """The schedules of a queue."""

    data: list[SchedulePublic]
    links: SchedulesLinksPublic

    @classmethod
    def of(
        cls, schedules: Iterable[Schedule], queue_id: int, paths: Paths
    ) -> Self:
        """Build the public form of the schedules of a queue."""
        return cls(
            data=[SchedulePublic.of(schedule, paths) for schedule in schedules],
            links=SchedulesLinksPublic(
                self=link(paths, "list_queue_schedules", queue_id=queue_id),
                queue=link(paths, "read_queue", queue_id=queue_id),
            ),
        )
