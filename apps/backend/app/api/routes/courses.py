"""Courses. Super users create and delete them, and members read them."""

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
