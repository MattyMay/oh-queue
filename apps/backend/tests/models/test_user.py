from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.entries import EntryEventKind
from app.core.roles import Role
from app.models.course import Course, CourseMember
from app.models.entry import Entry, EntryEvent
from app.models.queue import Queue
from app.models.user import User
from app.models.user_photo import UserPhoto

type AddReference = Callable[[AsyncSession, Queue, User], Awaitable[None]]
"""Add a row that refers to a user."""


async def _add_membership(db: AsyncSession, queue: Queue, user: User) -> None:
    """Make the user a student of the queue's course."""
    db.add(
        CourseMember(
            course_id=queue.course_id, user_id=user.id, role=Role.student
        )
    )


async def _add_entry(db: AsyncSession, queue: Queue, user: User) -> None:
    """Add an entry by the user to the queue."""
    db.add(Entry(queue_id=queue.id, student_id=user.id, description="A"))


async def _add_event_by(db: AsyncSession, queue: Queue, user: User) -> None:
    """Add an entry by another student, and a change to it by the user."""
    other = User(email="bob@school.example")
    db.add(other)
    await db.flush()
    entry = Entry(queue_id=queue.id, student_id=other.id, description="A")
    db.add(entry)
    await db.flush()
    db.add(
        EntryEvent(
            entry_id=entry.id, kind=EntryEventKind.pinned, actor_id=user.id
        )
    )


async def _add_photo(db: AsyncSession, _queue: Queue, user: User) -> None:
    """Store a photo of the user."""
    db.add(UserPhoto(user_id=user.id, data=b"photo", content_type="image/png"))


@pytest.mark.parametrize(
    "add_reference",
    [_add_membership, _add_entry, _add_event_by, _add_photo],
    ids=["membership", "entry", "event", "photo"],
)
async def test_the_database_refuses_to_delete_a_user_that_a_row_refers_to(
    db: AsyncSession, add_reference: AddReference
) -> None:
    queue, user = await _add_queue_and_user(db)
    await add_reference(db, queue, user)
    await db.commit()

    with pytest.raises(IntegrityError):
        await db.execute(delete(User).where(User.id == user.id))


async def _add_queue_and_user(db: AsyncSession) -> tuple[Queue, User]:
    """Add a queue in a course, and a user. Return the queue and the user."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    user = User(email="alice@school.example")
    db.add_all([course, user])
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add(queue)
    await db.commit()
    return queue, user
