from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.entries import EntryEventKind, EntryStatus, Outcome
from app.models.course import Course
from app.models.entry import Entry, EntryEvent
from app.models.queue import Queue
from app.models.user import User


async def test_the_database_refuses_a_second_open_entry_in_a_queue(
    db: AsyncSession,
) -> None:
    queue_id, user_id = await _add_queue_and_user(db)
    db.add(Entry(queue_id=queue_id, student_id=user_id, description="A"))
    await db.commit()
    db.add(
        Entry(
            queue_id=queue_id,
            student_id=user_id,
            description="B",
            status=EntryStatus.being_helped,
            helper_id=user_id,
        )
    )

    with pytest.raises(IntegrityError):
        await db.commit()


async def test_a_student_has_many_closed_entries_in_a_queue(
    db: AsyncSession,
) -> None:
    queue_id, user_id = await _add_queue_and_user(db)
    db.add_all(
        Entry(
            queue_id=queue_id,
            student_id=user_id,
            description=name,
            status=EntryStatus.closed,
            outcome=Outcome.helped,
        )
        for name in ["A", "B"]
    )
    db.add(Entry(queue_id=queue_id, student_id=user_id, description="C"))

    await db.commit()


@pytest.mark.parametrize(
    "values",
    [
        {"status": EntryStatus.being_helped},
        {"status": EntryStatus.waiting, "helper": True},
        {"status": EntryStatus.closed},
        {"status": EntryStatus.waiting, "outcome": Outcome.left},
    ],
)
async def test_the_database_refuses_an_entry_at_odds_with_its_status(
    db: AsyncSession, values: dict[str, Any]
) -> None:
    queue_id, user_id = await _add_queue_and_user(db)
    helper_id = user_id if values.pop("helper", False) else None
    db.add(
        Entry(
            queue_id=queue_id,
            student_id=user_id,
            description="A",
            helper_id=helper_id,
            **values,
        )
    )

    with pytest.raises(IntegrityError):
        await db.commit()


@pytest.mark.parametrize(
    "values",
    [
        {"kind": EntryEventKind.help_started},
        {"kind": EntryEventKind.handed_off},
        {"kind": EntryEventKind.pinned, "helper": True},
        {"kind": EntryEventKind.closed},
        {"kind": EntryEventKind.edited, "outcome": Outcome.helped},
    ],
)
async def test_the_database_refuses_an_event_at_odds_with_its_kind(
    db: AsyncSession, values: dict[str, Any]
) -> None:
    queue_id, user_id = await _add_queue_and_user(db)
    entry = Entry(queue_id=queue_id, student_id=user_id, description="A")
    db.add(entry)
    await db.commit()
    helper_id = user_id if values.pop("helper", False) else None
    db.add(EntryEvent(entry_id=entry.id, helper_id=helper_id, **values))

    with pytest.raises(IntegrityError):
        await db.commit()


async def _add_queue_and_user(db: AsyncSession) -> tuple[int, int]:
    """Add a queue in a course, and a user. Return their ids."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    user = User(email="alice@school.example")
    db.add_all([course, user])
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add(queue)
    await db.commit()
    return queue.id, user.id
