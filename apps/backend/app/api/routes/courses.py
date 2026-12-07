"""Courses. Super users create and delete them; admins add members."""

from fastapi import APIRouter, Response, status

from app.api.deps import Courses, CurrentUser
from app.api.responses import (
    CONFLICT,
    CREATED,
    FORBIDDEN,
    NOT_FOUND,
    UNAUTHORIZED,
)
from app.schemas import endpoints
from app.schemas.course import (
    CourseCreate,
    CoursePublic,
    CoursesWithRolePublic,
    MemberCreate,
    MemberPublic,
)

router = APIRouter(prefix="/courses", tags=["courses"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={**CREATED, **UNAUTHORIZED, **FORBIDDEN, **CONFLICT},
)
async def create_course(
    body: CourseCreate,
    user: CurrentUser,
    courses: Courses,
    response: Response,
) -> CoursePublic:
    """Create a course. Super users only.

    It answers 409 when a course already has the name, in any letter case.
    """
    course = await courses.create(user, body.name, body.timezone)
    response.headers["Location"] = endpoints.read_course(
        course_id=course.id
    ).href
    return CoursePublic.of(course)


@router.get("", responses=UNAUTHORIZED)
async def list_courses(
    user: CurrentUser, courses: Courses
) -> CoursesWithRolePublic:
    """Return the courses the signed-in user has a role in, by name.

    A super user gets every course, with the admin role.
    """
    return CoursesWithRolePublic.of(await courses.list_with_roles(user))


@router.get(
    "/{course_id}", responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND}
)
async def read_course(
    course_id: int, user: CurrentUser, courses: Courses
) -> CoursePublic:
    """Return a course to a member of it, or to a super user."""
    return CoursePublic.of(await courses.get(user, course_id))


@router.delete(
    "/{course_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def delete_course(
    course_id: int, user: CurrentUser, courses: Courses
) -> Response:
    """Delete a course and its memberships. Super users only."""
    await courses.delete(user, course_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{course_id}/members",
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        **UNAUTHORIZED,
        **FORBIDDEN,
        **NOT_FOUND,
        **CONFLICT,
    },
)
async def add_member(
    course_id: int,
    body: MemberCreate,
    user: CurrentUser,
    courses: Courses,
    response: Response,
) -> MemberPublic:
    """Give the user with an address a role in a course. Admins only.

    The user is added when they are new. It answers 409 when the user is
    already a member of the course.
    """
    member = await courses.add_member(user, course_id, body.email, body.role)
    response.headers["Location"] = endpoints.read_member(
        course_id=course_id, member_id=member.user.id
    ).href
    return MemberPublic.of(member)


@router.get(
    "/{course_id}/members/{member_id}",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def read_member(
    course_id: int,
    member_id: int,
    user: CurrentUser,
    courses: Courses,
) -> MemberPublic:
    """Return a member of a course.

    Admins of the course read any member. A member reads themselves.
    """
    return MemberPublic.of(await courses.get_member(user, course_id, member_id))
