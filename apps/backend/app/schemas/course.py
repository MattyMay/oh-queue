from typing import Annotated, Self
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.roles import Role
from app.schemas import endpoints
from app.schemas.link import AllowedActions, LinkPublic
from app.schemas.response import ResponseSchema
from app.schemas.user import UserPublic
from app.services.courses import (
    Course,
    CourseAction,
    Courses,
    CourseWithRole,
    Member,
    UserAction,
)

CourseName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


EmailAddress = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=320)
]


class CourseCreate(BaseModel):
    """The body that creates a course."""

    name: CourseName
    timezone: ZoneInfo


class CourseLinksPublic(ResponseSchema):
    """The requests the reader may send about a course now.

    An action's link is null when the reader may not take it now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    queues: LinkPublic
    add_queue: LinkPublic | None
    """Add a queue. The body is a `QueueCreate`."""
    add_member: LinkPublic | None
    """Give a user a role. The body is a `MemberCreate`."""
    delete: LinkPublic | None

    @classmethod
    def of(cls, course: Course | CourseWithRole) -> Self:
        """Build the links of a course, from what the reader may do to it."""
        allowed = AllowedActions(course.allowed_actions)
        course_id = course.id
        return cls(
            self=endpoints.read_course(course_id=course_id),
            queues=endpoints.list_queues(course_id=course_id),
            add_queue=allowed.link(
                CourseAction.add_queue,
                endpoints.create_queue(course_id=course_id),
            ),
            add_member=allowed.link(
                CourseAction.add_member,
                endpoints.add_member(course_id=course_id),
            ),
            delete=allowed.link(
                CourseAction.delete,
                endpoints.delete_course(course_id=course_id),
            ),
        )


class CoursePublic(ResponseSchema):
    """A course, as the API returns it."""

    id: int
    name: str
    timezone: ZoneInfo
    links: CourseLinksPublic

    @classmethod
    def of(cls, course: Course) -> Self:
        """Build the public form of a course."""
        return cls(
            id=course.id,
            name=course.name,
            timezone=course.timezone,
            links=CourseLinksPublic.of(course),
        )


class CourseWithRolePublic(ResponseSchema):
    """A course, and the role the signed-in user has in it."""

    id: int
    name: str
    role: Role
    links: CourseLinksPublic

    @classmethod
    def of(cls, course: CourseWithRole) -> Self:
        """Build the public form of a course and a role in it."""
        return cls(
            id=course.id,
            name=course.name,
            role=course.role,
            links=CourseLinksPublic.of(course),
        )


class CoursesLinksPublic(ResponseSchema):
    """The requests the reader may send about their courses now.

    An action's link is null when the reader may not take it now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    create_course: LinkPublic | None
    """Create a course. The body is a `CourseCreate`."""

    @classmethod
    def of(cls, courses: Courses) -> Self:
        """Build the links of the courses, from what the reader may do."""
        return cls(
            self=endpoints.list_courses(),
            create_course=AllowedActions(courses.allowed_actions).link(
                UserAction.create_course,
                endpoints.create_course(),
            ),
        )


class CoursesWithRolePublic(ResponseSchema):
    """Courses, and the role the signed-in user has in each."""

    data: list[CourseWithRolePublic]
    links: CoursesLinksPublic

    @classmethod
    def of(cls, courses: Courses) -> Self:
        """Build the public form of courses and the roles in them."""
        return cls(
            data=[
                CourseWithRolePublic.of(course) for course in courses.courses
            ],
            links=CoursesLinksPublic.of(courses),
        )


class MemberCreate(BaseModel):
    """The body that gives a user a role in a course."""

    email: EmailAddress
    role: Role


class MemberLinksPublic(ResponseSchema):
    """The links of a member of a course."""

    self: LinkPublic
    course: LinkPublic


class MemberPublic(ResponseSchema):
    """A user who has a role in a course."""

    course_id: int
    user: UserPublic
    role: Role
    links: MemberLinksPublic

    @classmethod
    def of(cls, member: Member) -> Self:
        """Build the public form of a member."""
        return cls(
            course_id=member.course_id,
            user=UserPublic.of(member.user),
            role=member.role,
            links=MemberLinksPublic(
                self=endpoints.read_member(
                    course_id=member.course_id, member_id=member.user.id
                ),
                course=endpoints.read_course(course_id=member.course_id),
            ),
        )
