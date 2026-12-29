"""Members of courses, and their roster. Admins of the course change them."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, Members
from app.api.responses import (
    CONFLICT,
    CREATED,
    FORBIDDEN,
    NOT_FOUND,
    UNAUTHORIZED,
)
from app.schemas import endpoints
from app.schemas.member import (
    MemberCreate,
    MemberPublic,
    MembersPublic,
    MemberUpdate,
    RosterChangePublic,
    RosterPreviewCreate,
    RosterUpdate,
    StaffChangePublic,
    StaffCreate,
)

router = APIRouter(prefix="/courses", tags=["members"])


@router.get(
    "/{course_id}/members",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def list_members(
    course_id: int, user: CurrentUser, members: Members
) -> MembersPublic:
    """Return the members of a course. Admins only.

    Admins come first, then staff, then students, each in order of address.
    """
    return MembersPublic.of(
        await members.list_for_course(user, course_id), course_id
    )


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
    members: Members,
    response: Response,
) -> MemberPublic:
    """Give the user with an address a role in a course. Admins only.

    The user is added when they are new. It answers 409 when the user is
    already a member of the course.
    """
    member = await members.add(user, course_id, body.email, body.role)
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
    members: Members,
) -> MemberPublic:
    """Return a member of a course.

    Admins of the course read any member. A member reads themselves.
    """
    return MemberPublic.of(await members.get(user, course_id, member_id))


@router.patch(
    "/{course_id}/members/{member_id}",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def change_member(
    course_id: int,
    member_id: int,
    body: MemberUpdate,
    user: CurrentUser,
    members: Members,
) -> MemberPublic:
    """Give a member another role. Admins only, and not for themselves."""
    return MemberPublic.of(
        await members.change_role(user, course_id, member_id, body.role)
    )


@router.delete(
    "/{course_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def remove_member(
    course_id: int, member_id: int, user: CurrentUser, members: Members
) -> Response:
    """Remove a member from a course. Admins only, and not for themselves.

    Their open entries in the course close as removed.
    """
    await members.remove(user, course_id, member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{course_id}/staff",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def add_staff(
    course_id: int, body: StaffCreate, user: CurrentUser, members: Members
) -> StaffChangePublic:
    """Give many users a staff role in a course. Admins only.

    A user is added when they are new. A member with a lower role gets the
    new one, and no role is lowered.
    """
    return StaffChangePublic.of(
        await members.add_staff(user, course_id, body.emails, body.role)
    )


@router.post(
    "/{course_id}/roster/preview",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def preview_roster(
    course_id: int,
    body: RosterPreviewCreate,
    user: CurrentUser,
    members: Members,
) -> RosterChangePublic:
    """Return what a roster would change now. Admins only.

    Nothing changes.
    """
    return RosterChangePublic.of(
        await members.preview_roster(user, course_id, body.emails)
    )


@router.put(
    "/{course_id}/roster",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def set_roster(
    course_id: int, body: RosterUpdate, user: CurrentUser, members: Members
) -> RosterChangePublic:
    """Make the students of a course those on a roster. Admins only.

    A student who is not on the roster is removed, and their open entries
    close as removed. Staff and admins keep their role. It returns what
    changed.
    """
    return RosterChangePublic.of(
        await members.set_roster(user, course_id, body.emails)
    )
