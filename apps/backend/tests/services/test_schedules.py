from datetime import UTC, date, datetime, timedelta

import pytest
import time_machine
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hours import HoursSource
from app.core.recurrence import Recurrence
from app.core.roles import Role
from app.models.course import Course, CourseMember
from app.models.queue import Queue
from app.models.queue_calendar import QueueCalendar
from app.models.queue_schedule import QueueSchedule
from app.models.time_interval import TimeInterval
from app.models.user import User as UserRow
from app.services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.services.schedules import ScheduleService
from app.services.system import SYSTEM
from app.services.users import User, to_user
from tests.build import schedule_service
from tests.ics import FEED_URL

MONDAYS_AND_WEDNESDAYS = Recurrence(
    rule="FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4",
    starts_at=datetime(2027, 1, 4, 15),  # noqa: DTZ001
    duration=timedelta(hours=1),
)
"""Mon 4, Wed 6, Mon 11, Wed 13 January 2027, 15:00 to 16:00 in Detroit."""

AN_HOUR_LATER = Recurrence(
    rule="FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4",
    starts_at=datetime(2027, 1, 4, 16),  # noqa: DTZ001
    duration=timedelta(hours=1),
)

THURSDAY = datetime(2027, 1, 7, 12, tzinfo=UTC)
"""After the first two occurrences, and before the last two."""


async def test_an_admin_adds_a_schedule_and_its_open_times(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)

    schedule = await _service(db).create(
        admin, queue_id, MONDAYS_AND_WEDNESDAYS
    )

    assert await _intervals(db) == [
        (date(2027, 1, 4), _utc(2027, 1, 4, 20), _utc(2027, 1, 4, 21)),
        (date(2027, 1, 6), _utc(2027, 1, 6, 20), _utc(2027, 1, 6, 21)),
        (date(2027, 1, 11), _utc(2027, 1, 11, 20), _utc(2027, 1, 11, 21)),
        (date(2027, 1, 13), _utc(2027, 1, 13, 20), _utc(2027, 1, 13, 21)),
    ]
    assert set(
        await db.scalars(select(TimeInterval.schedule_id).distinct())
    ) == {schedule.id}


async def test_staff_do_not_add_a_schedule(db: AsyncSession) -> None:
    queue_id, staff = await _add_queue(db, Role.staff)

    with pytest.raises(PermissionDeniedError):
        await _service(db).create(staff, queue_id, MONDAYS_AND_WEDNESDAYS)

    assert (await db.execute(select(QueueSchedule))).first() is None


async def test_adding_a_schedule_to_an_unknown_queue(
    db: AsyncSession,
) -> None:
    _, admin = await _add_queue(db, Role.admin)

    with pytest.raises(NotFoundError):
        await _service(db).create(admin, 404, MONDAYS_AND_WEDNESDAYS)


async def test_a_queue_with_a_calendar_does_not_take_a_schedule(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    await db.execute(
        update(Queue)
        .where(Queue.id == queue_id)
        .values(hours_source=HoursSource.calendar)
    )
    db.add(QueueCalendar(queue_id=queue_id, url=FEED_URL, pattern="lab"))
    await db.commit()

    with pytest.raises(ConflictError):
        await _service(db).create(admin, queue_id, MONDAYS_AND_WEDNESDAYS)

    assert (await db.execute(select(QueueSchedule))).first() is None


async def test_a_schedule_does_not_overlap_another_open_time(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    await _add_one_off(
        db, queue_id, _utc(2027, 1, 6, 20) + timedelta(minutes=30)
    )

    with pytest.raises(ConflictError):
        await _service(db).create(admin, queue_id, MONDAYS_AND_WEDNESDAYS)

    assert (await db.execute(select(QueueSchedule))).first() is None
    assert len(await _intervals(db)) == 1


async def test_a_schedule_does_not_overlap_itself(db: AsyncSession) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    longer_than_a_day = Recurrence(
        rule="FREQ=DAILY;COUNT=2",
        starts_at=datetime(2027, 1, 4, 15),  # noqa: DTZ001
        duration=timedelta(hours=25),
    )

    with pytest.raises(ConflictError):
        await _service(db).create(admin, queue_id, longer_than_a_day)

    assert (await db.execute(select(QueueSchedule))).first() is None


async def test_a_schedule_can_overlap_a_cancelled_open_time(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    await _add_one_off(db, queue_id, _utc(2027, 1, 6, 20), cancelled=True)

    await _service(db).create(admin, queue_id, MONDAYS_AND_WEDNESDAYS)

    assert await db.scalar(select(func.count()).select_from(TimeInterval)) == 5


async def test_two_queues_can_be_open_at_the_same_time(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    course_id = await db.scalar(
        select(Queue.course_id).where(Queue.id == queue_id)
    )
    remote = Queue(course_id=course_id, name="Remote")
    db.add(remote)
    await db.commit()
    await _add_one_off(db, remote.id, _utc(2027, 1, 6, 20))

    await _service(db).create(admin, queue_id, MONDAYS_AND_WEDNESDAYS)

    assert len(await _intervals(db)) == 5


async def test_changing_a_schedule_replaces_the_open_times_not_started(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    schedule = await _service(db).create(
        admin, queue_id, MONDAYS_AND_WEDNESDAYS
    )

    with time_machine.travel(THURSDAY, tick=False):
        await _service(db).change(admin, schedule.id, AN_HOUR_LATER)

    assert await _intervals(db) == [
        (date(2027, 1, 4), _utc(2027, 1, 4, 20), _utc(2027, 1, 4, 21)),
        (date(2027, 1, 6), _utc(2027, 1, 6, 20), _utc(2027, 1, 6, 21)),
        (date(2027, 1, 11), _utc(2027, 1, 11, 21), _utc(2027, 1, 11, 22)),
        (date(2027, 1, 13), _utc(2027, 1, 13, 21), _utc(2027, 1, 13, 22)),
    ]


async def test_changing_a_schedule_adds_no_open_times_in_the_past(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    schedule = await _service(db).create(
        admin, queue_id, MONDAYS_AND_WEDNESDAYS
    )
    tuesdays_and_thursdays = Recurrence(
        rule="FREQ=WEEKLY;BYDAY=TU,TH;COUNT=4",
        starts_at=datetime(2027, 1, 5, 15),  # noqa: DTZ001
        duration=timedelta(hours=1),
    )

    with time_machine.travel(THURSDAY, tick=False):
        await _service(db).change(admin, schedule.id, tuesdays_and_thursdays)

    assert [day for day, _, _ in await _intervals(db)] == [
        date(2027, 1, 4),
        date(2027, 1, 6),
        date(2027, 1, 7),
        date(2027, 1, 12),
        date(2027, 1, 14),
    ]


async def test_changing_a_schedule_keeps_its_cancelled_open_times(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    schedule = await _service(db).create(
        admin, queue_id, MONDAYS_AND_WEDNESDAYS
    )
    await db.execute(
        update(TimeInterval)
        .where(TimeInterval.occurrence_date == date(2027, 1, 11))
        .values(cancelled=True)
    )
    await db.commit()

    with time_machine.travel(THURSDAY, tick=False):
        await _service(db).change(admin, schedule.id, AN_HOUR_LATER)

    cancelled = await db.scalars(
        select(TimeInterval.start_time).where(TimeInterval.cancelled)
    )
    assert list(cancelled) == [_utc(2027, 1, 11, 20)]
    assert (
        date(2027, 1, 11),
        _utc(2027, 1, 11, 21),
        _utc(2027, 1, 11, 22),
    ) not in (await _intervals(db))


async def test_a_changed_schedule_does_not_overlap_another_open_time(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    schedule = await _service(db).create(
        admin, queue_id, MONDAYS_AND_WEDNESDAYS
    )
    await _add_one_off(
        db, queue_id, _utc(2027, 1, 13, 21) + timedelta(minutes=30)
    )
    before = await _intervals(db)

    with (
        time_machine.travel(THURSDAY, tick=False),
        pytest.raises(ConflictError),
    ):
        await _service(db).change(admin, schedule.id, AN_HOUR_LATER)

    assert await _intervals(db) == before


async def test_staff_do_not_change_a_schedule(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    schedule = await _service(db).create(
        admin, queue_id, MONDAYS_AND_WEDNESDAYS
    )
    staff = await _add_member(db, queue_id, "staff@school.example", Role.staff)

    with pytest.raises(PermissionDeniedError):
        await _service(db).change(staff, schedule.id, AN_HOUR_LATER)


async def test_changing_an_unknown_schedule(db: AsyncSession) -> None:
    _, admin = await _add_queue(db, Role.admin)

    with pytest.raises(NotFoundError):
        await _service(db).change(admin, 404, AN_HOUR_LATER)


async def test_deleting_a_schedule_keeps_the_open_times_that_started(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    schedule = await _service(db).create(
        admin, queue_id, MONDAYS_AND_WEDNESDAYS
    )

    with time_machine.travel(THURSDAY, tick=False):
        await _service(db).delete(admin, schedule.id)

    assert (await db.execute(select(QueueSchedule))).first() is None
    assert await _intervals(db) == [
        (date(2027, 1, 4), _utc(2027, 1, 4, 20), _utc(2027, 1, 4, 21)),
        (date(2027, 1, 6), _utc(2027, 1, 6, 20), _utc(2027, 1, 6, 21)),
    ]
    assert set(await db.scalars(select(TimeInterval.schedule_id))) == {None}


async def test_deleting_the_last_schedule_frees_the_queue(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    schedule = await _service(db).create(
        admin, queue_id, MONDAYS_AND_WEDNESDAYS
    )

    await _service(db).delete(admin, schedule.id)

    assert await _source(db, queue_id) is None


async def test_deleting_one_of_two_schedules_keeps_the_source(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    first = await _service(db).create(admin, queue_id, MONDAYS_AND_WEDNESDAYS)
    await _service(db).create(admin, queue_id, AN_HOUR_LATER)

    await _service(db).delete(admin, first.id)

    assert await _source(db, queue_id) is HoursSource.schedules


async def test_staff_do_not_delete_a_schedule(
    db: AsyncSession,
) -> None:
    queue_id, admin = await _add_queue(db, Role.admin)
    schedule = await _service(db).create(
        admin, queue_id, MONDAYS_AND_WEDNESDAYS
    )
    staff = await _add_member(db, queue_id, "staff@school.example", Role.staff)

    with pytest.raises(PermissionDeniedError):
        await _service(db).delete(staff, schedule.id)

    assert (await db.execute(select(QueueSchedule))).first() is not None


async def test_deleting_an_unknown_schedule(db: AsyncSession) -> None:
    _, admin = await _add_queue(db, Role.admin)

    with pytest.raises(NotFoundError):
        await _service(db).delete(admin, 404)


async def test_a_member_lists_the_schedules_of_a_queue_in_order(
    db: AsyncSession,
) -> None:
    queue_id, student = await _add_queue(db, Role.student)
    tuesday = await _service(db).create(
        SYSTEM,
        queue_id,
        Recurrence(
            rule="FREQ=DAILY;COUNT=1",
            starts_at=datetime(2027, 1, 5, 9),  # noqa: DTZ001
            duration=timedelta(hours=1),
        ),
    )
    monday = await _service(db).create(SYSTEM, queue_id, AN_HOUR_LATER)

    schedules = await _service(db).list_for_queue(student, queue_id)

    assert [schedule.id for schedule in schedules] == [monday.id, tuesday.id]


async def test_a_non_member_does_not_list_schedules(db: AsyncSession) -> None:
    queue_id, _ = await _add_queue(db, Role.student)
    row = UserRow(email="outsider@school.example")
    db.add(row)
    await db.commit()
    outsider = to_user(row)

    with pytest.raises(PermissionDeniedError):
        await _service(db).list_for_queue(outsider, queue_id)


async def test_listing_the_schedules_of_an_unknown_queue(
    db: AsyncSession,
) -> None:
    _, admin = await _add_queue(db, Role.admin)

    with pytest.raises(NotFoundError):
        await _service(db).list_for_queue(admin, 404)


async def _source(db: AsyncSession, queue_id: int) -> HoursSource | None:
    """Return where a queue takes its open times from."""
    return await db.scalar(
        select(Queue.hours_source).where(Queue.id == queue_id)
    )


def _service(db: AsyncSession) -> ScheduleService:
    """The schedule service, on the test database."""
    return schedule_service(db)


async def _add_queue(db: AsyncSession, role: Role) -> tuple[int, User]:
    """Add a queue in a Detroit course, and a member with a role in it."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add(queue)
    await db.commit()
    member = await _add_member(db, queue.id, "member@school.example", role)
    return queue.id, member


async def _add_member(
    db: AsyncSession, queue_id: int, email: str, role: Role
) -> User:
    """Add a user with a role in a queue's course."""
    course_id = await db.scalar(
        select(Queue.course_id).where(Queue.id == queue_id)
    )
    assert course_id is not None
    row = UserRow(email=email)
    db.add(row)
    await db.flush()
    db.add(CourseMember(course_id=course_id, user_id=row.id, role=role))
    await db.commit()
    return to_user(row)


async def _add_one_off(
    db: AsyncSession, queue_id: int, start: datetime, *, cancelled: bool = False
) -> None:
    """Add a one-off open time of an hour to a queue."""
    db.add(
        TimeInterval(
            queue_id=queue_id,
            start_time=start,
            end_time=start + timedelta(hours=1),
            cancelled=cancelled,
        )
    )
    await db.commit()


async def _intervals(
    db: AsyncSession,
) -> list[tuple[date | None, datetime, datetime]]:
    """Return the open times that are not cancelled, in order."""
    rows = await db.execute(
        select(
            TimeInterval.occurrence_date,
            TimeInterval.start_time,
            TimeInterval.end_time,
        )
        .where(~TimeInterval.cancelled)
        .order_by(TimeInterval.start_time)
    )
    return list(rows.tuples())


def _utc(year: int, month: int, day: int, hour: int) -> datetime:
    """Return an hour, in UTC."""
    return datetime(year, month, day, hour, tzinfo=UTC)
