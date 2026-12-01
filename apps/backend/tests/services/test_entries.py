import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import Role
from app.models.course import Course, CourseMember
from app.models.entry import Entry
from app.models.queue import Queue
from app.models.user import User
from app.services.errors import PermissionDeniedError
from app.services.system import SYSTEM
from app.services.users import to_user
from tests.build import entry_service


async def test_the_app_itself_does_not_start_help(db: AsyncSession) -> None:
    course = Course(name="EECS 280", timezone="America/Detroit")
    student = User(email="alice@school.example")
    db.add_all([course, student])
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add_all(
        [
            queue,
            CourseMember(
                course_id=course.id, user_id=student.id, role=Role.student
            ),
        ]
    )
    await db.flush()
    entry = Entry(queue_id=queue.id, student_id=student.id, description="A")
    db.add(entry)
    await db.commit()

    with pytest.raises(PermissionDeniedError):
        await entry_service(db).start_help(SYSTEM, entry.id)


async def test_a_student_who_left_the_course_does_not_read_their_entry(
    db: AsyncSession,
) -> None:
    course = Course(name="EECS 280", timezone="America/Detroit")
    student = User(email="alice@school.example")
    db.add_all([course, student])
    await db.flush()
    queue = Queue(course_id=course.id, name="Lab")
    db.add(queue)
    await db.flush()
    entry = Entry(queue_id=queue.id, student_id=student.id, description="A")
    db.add(entry)
    await db.flush()
    await db.execute(
        delete(CourseMember).where(CourseMember.user_id == student.id)
    )
    await db.commit()

    with pytest.raises(PermissionDeniedError):
        await entry_service(db).get(to_user(student), entry.id)
