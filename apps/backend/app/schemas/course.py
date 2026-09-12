from collections.abc import Iterable
from typing import Annotated, Self
from zoneinfo import ZoneInfo

from pydantic import BaseModel, StringConstraints

from app.core.roles import Role
from app.services.courses import Course, CourseWithRole

CourseName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class CourseCreate(BaseModel):
    """The body that creates a course."""

    name: CourseName
    timezone: ZoneInfo


class CoursePublic(BaseModel):
    """A course, as the API returns it."""

    id: int
    name: str
    timezone: ZoneInfo

    @classmethod
    def of(cls, course: Course) -> Self:
        """Build the public form of a course."""
        return cls(id=course.id, name=course.name, timezone=course.timezone)


class CourseWithRolePublic(BaseModel):
    """A course, and the role the signed-in user has in it."""

    id: int
    name: str
    role: Role

    @classmethod
    def of(cls, course: CourseWithRole) -> Self:
        """Build the public form of a course and a role in it."""
        return cls(id=course.id, name=course.name, role=course.role)


class CoursesWithRolePublic(BaseModel):
    """Courses, and the role the signed-in user has in each."""

    data: list[CourseWithRolePublic]

    @classmethod
    def of(cls, courses: Iterable[CourseWithRole]) -> Self:
        """Build the public form of courses and the roles in them."""
        return cls(data=[CourseWithRolePublic.of(course) for course in courses])
