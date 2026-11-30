from typing import Annotated, Self, assert_never
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.roles import Role
from app.schemas.link import LinkPublic, Method, Paths, link, offer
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


class CourseLinksPublic(BaseModel):
    """The requests the reader may send about a course now.

    There is one link for each `CourseAction`, with the action's name. It
    is null when the reader may not take the action now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    read_queues: LinkPublic | None
    add_queue: LinkPublic | None
    """Add a queue. The body is a `QueueCreate`."""
    add_member: LinkPublic | None
    """Give a user a role. The body is a `MemberCreate`."""
    delete: LinkPublic | None

    @classmethod
    def of(cls, course: Course | CourseWithRole, paths: Paths) -> Self:
        """Build the links of a course, from what the reader may do to it."""

        def to(action: CourseAction) -> LinkPublic | None:
            return offer(
                paths,
                course.actions,
                action,
                _course_route(action),
                course_id=course.id,
            )

        return cls(
            self=link(paths, "read_course", course_id=course.id),
            read_queues=to(CourseAction.read_queues),
            add_queue=to(CourseAction.add_queue),
            add_member=to(CourseAction.add_member),
            delete=to(CourseAction.delete),
        )


def _course_route(action: CourseAction) -> tuple[str, Method]:
    """Return the name and the method of the route that takes an action."""
    match action:
        case CourseAction.read_queues:
            route = "list_queues", "GET"
        case CourseAction.add_queue:
            route = "create_queue", "POST"
        case CourseAction.add_member:
            route = "add_member", "POST"
        case CourseAction.delete:
            route = "delete_course", "DELETE"
        case _:
            assert_never(action)
    return route


class CoursePublic(BaseModel):
    """A course, as the API returns it."""

    id: int
    name: str
    timezone: ZoneInfo
    links: CourseLinksPublic

    @classmethod
    def of(cls, course: Course, paths: Paths) -> Self:
        """Build the public form of a course."""
        return cls(
            id=course.id,
            name=course.name,
            timezone=course.timezone,
            links=CourseLinksPublic.of(course, paths),
        )


class CourseWithRolePublic(BaseModel):
    """A course, and the role the signed-in user has in it."""

    id: int
    name: str
    role: Role
    links: CourseLinksPublic

    @classmethod
    def of(cls, course: CourseWithRole, paths: Paths) -> Self:
        """Build the public form of a course and a role in it."""
        return cls(
            id=course.id,
            name=course.name,
            role=course.role,
            links=CourseLinksPublic.of(course, paths),
        )


class CoursesLinksPublic(BaseModel):
    """The requests the reader may send about their courses now.

    There is one link for each `UserAction`, with the action's name. It is
    null when the reader may not take the action now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    create_course: LinkPublic | None
    """Create a course. The body is a `CourseCreate`."""

    @classmethod
    def of(cls, courses: Courses, paths: Paths) -> Self:
        """Build the links of the courses, from what the reader may do."""
        return cls(
            self=link(paths, "list_courses"),
            create_course=offer(
                paths,
                courses.actions,
                UserAction.create_course,
                _user_route(UserAction.create_course),
            ),
        )


def _user_route(action: UserAction) -> tuple[str, Method]:
    """Return the name and the method of the route that takes an action."""
    match action:
        case UserAction.create_course:
            route = "create_course", "POST"
        case _:
            assert_never(action)
    return route


class CoursesWithRolePublic(BaseModel):
    """Courses, and the role the signed-in user has in each."""

    data: list[CourseWithRolePublic]
    links: CoursesLinksPublic

    @classmethod
    def of(cls, courses: Courses, paths: Paths) -> Self:
        """Build the public form of courses and the roles in them."""
        return cls(
            data=[
                CourseWithRolePublic.of(course, paths)
                for course in courses.courses
            ],
            links=CoursesLinksPublic.of(courses, paths),
        )


class MemberCreate(BaseModel):
    """The body that gives a user a role in a course."""

    email: EmailAddress
    role: Role


class MemberLinksPublic(BaseModel):
    """The links of a member of a course."""

    self: LinkPublic
    course: LinkPublic


class MemberPublic(BaseModel):
    """A user who has a role in a course."""

    course_id: int
    user: UserPublic
    role: Role
    links: MemberLinksPublic

    @classmethod
    def of(cls, member: Member, paths: Paths) -> Self:
        """Build the public form of a member."""
        return cls(
            course_id=member.course_id,
            user=UserPublic.of(member.user),
            role=member.role,
            links=MemberLinksPublic(
                self=link(
                    paths,
                    "read_member",
                    course_id=member.course_id,
                    user_id=member.user.id,
                ),
                course=link(paths, "read_course", course_id=member.course_id),
            ),
        )
