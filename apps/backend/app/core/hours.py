import enum


class HoursSource(enum.Enum):
    """Where a queue takes its open times from."""

    schedules = "schedules"
    calendar = "calendar"
