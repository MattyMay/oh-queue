from collections.abc import Iterable
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.roles import Role, StaffRole
from app.schemas import endpoints
from app.schemas.link import AllowedActions, LinkPublic
from app.schemas.response import ResponseSchema
from app.schemas.user import UserPublic
from app.services.members import (
    Member,
    MemberAction,
    RosterChange,
    StaffChange,
)

EmailAddress = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$"
    ),
]
"""An address in its broad shape. A user is never deleted, so a wrong paste
must not add users whose address cannot be one."""

EmailAddresses = Annotated[
    list[EmailAddress], Field(min_length=1, max_length=5000)
]


class MemberCreate(BaseModel):
    """The body that gives a user a role in a course."""

    email: EmailAddress
    role: Role


class MemberUpdate(BaseModel):
    """The body that gives a member another role."""

    role: Role


class StaffCreate(BaseModel):
    """The body that gives many users a staff role in a course."""

    emails: EmailAddresses
    role: StaffRole


class RosterPreviewCreate(BaseModel):
    """The body that asks what a roster would change."""

    emails: EmailAddresses


class RosterUpdate(BaseModel):
    """The body that replaces the students of a course."""

    emails: EmailAddresses


class MemberLinksPublic(ResponseSchema):
    """The requests the reader may send about a member now.

    An action's link is null when the reader may not take it now.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)

    self: LinkPublic
    course: LinkPublic
    change_role: LinkPublic | None
    """Give the member another role. The body is a `MemberUpdate`."""
    remove: LinkPublic | None
    """Remove the member from the course."""


class MemberPublic(ResponseSchema):
    """A user who has a role in a course."""

    course_id: int
    user: UserPublic
    role: Role
    links: MemberLinksPublic

    @classmethod
    def of(cls, member: Member) -> Self:
        """Build the public form of a member."""
        allowed = AllowedActions(member.allowed_actions)
        course_id, member_id = member.course_id, member.user.id
        return cls(
            course_id=course_id,
            user=UserPublic.of(member.user),
            role=member.role,
            links=MemberLinksPublic(
                self=endpoints.read_member(
                    course_id=course_id, member_id=member_id
                ),
                course=endpoints.read_course(course_id=course_id),
                change_role=allowed.link(
                    MemberAction.change_role,
                    endpoints.change_member(
                        course_id=course_id, member_id=member_id
                    ),
                ),
                remove=allowed.link(
                    MemberAction.remove,
                    endpoints.remove_member(
                        course_id=course_id, member_id=member_id
                    ),
                ),
            ),
        )


class MembersLinksPublic(ResponseSchema):
    """The links of the members of a course."""

    self: LinkPublic
    course: LinkPublic


class MembersPublic(ResponseSchema):
    """The members of a course."""

    data: list[MemberPublic]
    links: MembersLinksPublic

    @classmethod
    def of(cls, members: Iterable[Member], course_id: int) -> Self:
        """Build the public form of the members of a course."""
        return cls(
            data=[MemberPublic.of(member) for member in members],
            links=MembersLinksPublic(
                self=endpoints.list_members(course_id=course_id),
                course=endpoints.read_course(course_id=course_id),
            ),
        )


class StaffChangePublic(ResponseSchema):
    """What happened to each address that was given a staff role."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    added: list[str]
    """The addresses that are new in the course."""
    raised: list[str]
    """The members who had a lower role."""
    unchanged: list[str]
    """The members who had the role, or a higher one."""

    @classmethod
    def of(cls, change: StaffChange) -> Self:
        """Build the public form of a change to the staff."""
        return cls(
            added=change.added,
            raised=change.raised,
            unchanged=change.unchanged,
        )


class RosterChangePublic(ResponseSchema):
    """What a roster changes in the members of a course."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    added: list[str]
    """The addresses that become students."""
    removed: list[UserPublic]
    """The students who are not on the roster."""
    kept: int
    """How many students are on the roster already."""
    staff: list[str]
    """The addresses on the roster whose staff role does not change."""

    @classmethod
    def of(cls, change: RosterChange) -> Self:
        """Build the public form of a change to the roster."""
        return cls(
            added=change.added,
            removed=[UserPublic.of(user) for user in change.removed],
            kept=change.kept,
            staff=change.staff,
        )
