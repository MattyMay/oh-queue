import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import Role
from app.models.course import Course, CourseMember
from app.models.queue import Queue
from app.models.user import User as UserRow
from app.services.errors import NotFoundError, PermissionDeniedError
from app.services.queues import QueueAction
from app.services.system import SYSTEM
from app.services.users import User, to_user
from tests.build import queue_service


async def test_load_finds_no_missing_queue(db: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await queue_service(db).load(SYSTEM, 1, QueueAction.read_entries)


async def test_load_refuses_a_non_member(db: AsyncSession) -> None:
    queue_id = await _add_queue(db)
    user = await _add_user(db)

    with pytest.raises(PermissionDeniedError):
        await queue_service(db).load(user, queue_id, QueueAction.read_entries)


async def test_load_gives_the_queue_and_its_course_to_a_member(
    db: AsyncSession,
) -> None:
    queue_id = await _add_queue(db)
    user = await _add_user(db)
    queue = await db.get_one(Queue, queue_id)
    db.add(
        CourseMember(
            course_id=queue.course_id, user_id=user.id, role=Role.student
        )
    )
    await db.commit()

    row = await queue_service(db).load(user, queue_id, QueueAction.read_entries)

    assert row.id == queue_id
    assert row.course.timezone == "America/Detroit"


async def _add_queue(db: AsyncSession) -> int:
    """Add a queue in a Detroit course. Return its id."""
    course = Course(name="EECS 280", timezone="America/Detroit")
    db.add(course)
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add(queue)
    await db.commit()
    return queue.id


async def _add_user(db: AsyncSession) -> User:
    """Add a user who is in no course."""
    row = UserRow(email="member@school.example")
    db.add(row)
    await db.commit()
    return to_user(row)
