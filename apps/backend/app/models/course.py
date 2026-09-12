from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.roles import Role
from app.db.base import Base, TimestampMixin, relationship

if TYPE_CHECKING:
    from app.models.queue import Queue
    from app.models.user import User


class CourseMember(Base, TimestampMixin):
    """A user that is member of the course."""

    __tablename__ = "course_member"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("course.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), primary_key=True
    )
    course: Mapped["Course"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(back_populates="memberships")
    role: Mapped[Role]


class Course(Base, TimestampMixin):
    """A course which may have one or more queues."""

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


Index("course_lower_name_key", func.lower(Course.name), unique=True)
