from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, PrimaryKeyConstraint, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.roles import Role
from app.db.base import Base, TimestampMixin, relationship

if TYPE_CHECKING:
    from app.models.queue import Queue
    from app.models.user import User


COURSE_MEMBER_KEY = PrimaryKeyConstraint(
    "course_id", "user_id", name="course_member_pkey"
)
"""One membership for each user in a course."""


class CourseMember(Base, TimestampMixin):
    """A user who has a role in a course."""

    __tablename__ = "course_member"
    __table_args__ = (COURSE_MEMBER_KEY,)

    course_id: Mapped[int] = mapped_column(
        ForeignKey("course.id", ondelete="CASCADE")
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE")
    )
    course: Mapped["Course"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(back_populates="memberships")
    role: Mapped[Role]


class Course(Base, TimestampMixin):
    """A class that runs office hours.

    A course continues from one semester to the next. Its members change.
    """

    __tablename__ = "course"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    timezone: Mapped[str] = mapped_column(String(64))
    members: Mapped[list["CourseMember"]] = relationship(
        back_populates="course",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    queues: Mapped[list["Queue"]] = relationship(
        back_populates="course",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


COURSE_NAME_KEY = Index(
    "course_lower_name_key", func.lower(Course.name), unique=True
)
"""One course for each name, in any letter case."""
