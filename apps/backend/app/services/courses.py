import enum
from dataclasses import dataclass
from typing import assert_never
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app import models
from app.core.roles import Role
from app.services.access import AccessService, Actor
from app.services.errors import ConflictError, NotFoundError
from app.services.rules import (
    Rule,
    is_admin,
    is_member,
    is_superuser,
)
from app.services.system import System
from app.services.users import User, find_or_add_row, to_user


class CourseAction(enum.Enum):
    """What a reader may do to a course."""

    read_queues = "read_queues"
    add_queue = "add_queue"
    add_member = "add_member"
    delete = "delete"


class UserAction(enum.Enum):
    """What the signed-in user may do outside any course."""

    create_course = "create_course"


@dataclass(frozen=True, slots=True, kw_only=True)
class Course:
    """A course which may have one or more queues.

    `actions` holds what the actor who asked for it may do to it now.
    """

    id: int
    name: str
    timezone: ZoneInfo
    actions: frozenset[CourseAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class CourseWithRole:
    """A course, the role an actor has in it, and what they may do to it."""

    id: int
    name: str
    role: Role
    actions: frozenset[CourseAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class Courses:
    """The courses an actor has a role in.

    `actions` holds what the actor may do outside any course.
    """

    courses: list[CourseWithRole]
    actions: frozenset[UserAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class Member:
    """A user who has a role in a course."""

    course_id: int
    user: User
    role: Role


class CourseService:
    """Creates, lists, reads, and deletes courses, and adds members."""

    def __init__(self, db: AsyncSession, access: AccessService) -> None:
        self._db = db
        self._access = access

    async def create(
        self, actor: Actor, name: str, timezone: ZoneInfo
    ) -> Course:
        """Create a course.

        Args:
            actor: Who asks. Only a super user may create a course.
            name: The course's name.
            timezone: The time zone the course's times are in.

        Returns:
            The course.

        Raises:
            PermissionDeniedError: The actor is not a super user.
            ConflictError: A course already has the name, in any letter
                case.
        """
        _user_rule(UserAction.create_course).check(
            actor, None, None, UserAction.create_course.value
        )
        row = await self._db.scalar(
            insert(models.Course)
            .values(name=name, timezone=timezone.key)
            .on_conflict_do_nothing(
                index_elements=[func.lower(models.Course.name)]
            )
            .returning(models.Course)
        )
        if row is None:
            msg = "A course already has this name"
            raise ConflictError(msg)
        return _to_course(row, actor, Role.admin)

    async def list_with_roles(self, actor: Actor) -> Courses:
        """Return the courses an actor has a role in, by name.

        A super user has the admin role in every course, so they get every
        course.

        Args:
            actor: Who asks.

        Returns:
            The courses and the actor's role in each, sorted by name in any
            letter case, with what the actor may do outside any course.
        """
        roles = await self._access.roles(actor)
        rows = await self._db.scalars(
            select(models.Course)
            .where(models.Course.id.in_(roles))
            .order_by(func.lower(models.Course.name))
        )
        return Courses(
            courses=[_with_role(row, actor, roles[row.id]) for row in rows],
            actions=frozenset(
                action
                for action in UserAction
                if _user_rule(action).allows(actor, None, None)
            ),
        )

    async def get(self, actor: Actor, course_id: int) -> Course:
        """Return a course.

        Args:
            actor: Who asks. Any member of the course may read it.
            course_id: The course.

        Returns:
            The course.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The actor is not a member of the course.
        """
        row = await self._row(course_id)
        await self._access.require_role(actor, course_id, Role.student)
        return _to_course(
            row, actor, await self._access.role_in(actor, course_id)
        )

    async def delete(self, actor: Actor, course_id: int) -> None:
        """Delete a course and its memberships.

        Args:
            actor: Who asks. Only a super user may delete a course.
            course_id: The course.

        Raises:
            PermissionDeniedError: The actor is not a super user.
            NotFoundError: The course does not exist.
        """
        await self._db.delete(
            await self.load(actor, course_id, CourseAction.delete)
        )
        await self._db.flush()

    async def add_member(
        self, actor: Actor, course_id: int, email: str, role: Role
    ) -> Member:
        """Give the user with an address a role in a course.

        Args:
            actor: Who asks. Only an admin of the course may add a member.
            course_id: The course.
            email: The user's address. The user is added when they are new.
            role: The role to give.

        Returns:
            The new member.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
            ConflictError: The user is already a member of the course.
        """
        await self.load(actor, course_id, CourseAction.add_member)
        user = await find_or_add_row(self._db, email)
        member = await self._db.scalar(
            insert(models.CourseMember)
            .values(course_id=course_id, user_id=user.id, role=role)
            .on_conflict_do_nothing(
                index_elements=[
                    models.CourseMember.course_id,
                    models.CourseMember.user_id,
                ]
            )
            .returning(models.CourseMember)
        )
        if member is None:
            msg = "Already a member of this course"
            raise ConflictError(msg)
        return Member(course_id=course_id, user=to_user(user), role=role)

    async def get_member(
        self, actor: Actor, course_id: int, user_id: int
    ) -> Member:
        """Return a member of a course.

        Args:
            actor: Who asks. An admin of the course may read any member. A
                member may read themselves.
            course_id: The course.
            user_id: The member's user.

        Returns:
            The member.

        Raises:
            NotFoundError: The course does not exist, or the user is not a
                member of it.
            PermissionDeniedError: The actor is not a member of the course,
                or reads another member without the admin role.
        """
        minimum = Role.student if _user_id(actor) == user_id else Role.admin
        await self._access.require_role(actor, course_id, minimum)
        member = await self._db.scalar(
            select(models.CourseMember)
            .where(
                models.CourseMember.course_id == course_id,
                models.CourseMember.user_id == user_id,
            )
            .options(joinedload(models.CourseMember.user))
        )
        if member is None:
            msg = "Member not found"
            raise NotFoundError(msg)
        return Member(
            course_id=course_id, user=to_user(member.user), role=member.role
        )

    async def load(
        self, actor: Actor, course_id: int, action: CourseAction
    ) -> models.Course:
        """Load a course, when the action's rule allows the actor.

        Args:
            actor: Who asks.
            course_id: The course.
            action: What the actor is about to do to the course.

        Returns:
            The course's row.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The rule refuses the actor.
        """
        row = await self._row(course_id)
        role = await self._access.role_in(actor, course_id)
        _rule(action).check(actor, role, None, action.value)
        return row

    async def _row(self, course_id: int) -> models.Course:
        """Return the row of a course, or raise NotFoundError."""
        row = await self._db.get(models.Course, course_id)
        if row is None:
            msg = "Course not found"
            raise NotFoundError(msg)
        return row


def _user_id(actor: Actor) -> int | None:
    """Return the actor's user id, or None for the app itself."""
    return None if isinstance(actor, System) else actor.id


def _rule(action: CourseAction) -> Rule[None]:
    """Return who may take an action on a course."""
    match action:
        case CourseAction.read_queues:
            rule = Rule[None](who=is_member)
        case CourseAction.add_queue | CourseAction.add_member:
            rule = Rule[None](who=is_admin)
        case CourseAction.delete:
            rule = Rule[None](who=is_superuser)
        case _:
            assert_never(action)
    return rule


def _user_rule(action: UserAction) -> Rule[None]:
    """Return who may take an action outside any course."""
    match action:
        case UserAction.create_course:
            rule = Rule[None](who=is_superuser)
        case _:
            assert_never(action)
    return rule


def _actions(actor: Actor, role: Role | None) -> frozenset[CourseAction]:
    """Return what an actor with a role may do to a course."""
    return frozenset(
        action
        for action in CourseAction
        if _rule(action).allows(actor, role, None)
    )


def _to_course(row: models.Course, actor: Actor, role: Role | None) -> Course:
    """Copy a course row into a `Course`, for an actor with a role."""
    return Course(
        id=row.id,
        name=row.name,
        timezone=ZoneInfo(row.timezone),
        actions=_actions(actor, role),
    )


def _with_role(row: models.Course, actor: Actor, role: Role) -> CourseWithRole:
    """Copy a course row and a role into a `CourseWithRole`."""
    return CourseWithRole(
        id=row.id, name=row.name, role=role, actions=_actions(actor, role)
    )
