from dataclasses import dataclass
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app import models
from app.core.roles import Role
from app.services.access import AccessService, Actor
from app.services.duplicates import refuse_duplicate
from app.services.errors import NotFoundError
from app.services.rules import (
    Action,
    Guard,
    Permission,
    Rule,
    allowed_actions,
    check_action,
    is_admin,
    is_member,
    is_superuser,
    no_state,
)
from app.services.system import System
from app.services.users import User, find_or_add_row, to_user


class CourseAction(Action):
    """What a reader may do to a course, and who may."""

    read = Rule[None](who=is_member)
    read_member = Rule[None](who=is_admin)
    add_queue = Rule[None](who=is_admin)
    add_member = Rule[None](who=is_admin)
    delete = Rule[None](who=is_superuser)


class UserAction(Action):
    """What the signed-in user may do outside any course, and who may."""

    create_course = Rule[None](who=is_superuser)


@dataclass(frozen=True, slots=True, kw_only=True)
class Course:
    """A course which may have one or more queues.

    `allowed_actions` holds what the actor who asked for it may do to it now.
    """

    id: int
    name: str
    timezone: ZoneInfo
    allowed_actions: frozenset[CourseAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class CourseWithRole:
    """A course, the role an actor has in it, and what they may do to it."""

    id: int
    name: str
    role: Role
    allowed_actions: frozenset[CourseAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class Courses:
    """The courses an actor has a role in.

    `allowed_actions` holds what the actor may do outside any course.
    """

    courses: list[CourseWithRole]
    allowed_actions: frozenset[UserAction]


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
        self._guard = Guard[models.Course, None, CourseAction](
            access, CourseAction, no_state
        )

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
        check_action(UserAction.create_course, actor, None, None)
        course = models.Course(name=name, timezone=timezone.key)
        async with refuse_duplicate(
            self._db, models.COURSE_NAME_KEY, "A course already has this name"
        ):
            self._db.add(course)
        return _to_course(
            course,
            await self._guard.allowed_actions(actor, Role.admin, course),
        )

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
        courses = await self._db.scalars(
            select(models.Course)
            .where(models.Course.id.in_(roles))
            .order_by(func.lower(models.Course.name))
        )
        return Courses(
            courses=[
                _with_role(
                    course,
                    roles[course.id],
                    await self._guard.allowed_actions(
                        actor, roles[course.id], course
                    ),
                )
                for course in courses
            ],
            allowed_actions=allowed_actions(UserAction, actor, None, None),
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
        course, permission = await self._load_with_permission(
            actor, course_id, CourseAction.read
        )
        return _to_course(course, permission.allowed_actions)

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
        async with refuse_duplicate(
            self._db,
            models.COURSE_MEMBER_KEY,
            "Already a member of this course",
        ):
            self._db.add(
                models.CourseMember(
                    course_id=course_id, user_id=user.id, role=role
                )
            )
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
        action = (
            CourseAction.read
            if _user_id(actor) == user_id
            else CourseAction.read_member
        )
        await self.load(actor, course_id, action)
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
        course, _permission = await self._load_with_permission(
            actor, course_id, action
        )
        return course

    async def _load_with_permission(
        self, actor: Actor, course_id: int, action: CourseAction
    ) -> tuple[models.Course, Permission[CourseAction]]:
        """Load a course, when the action's rule allows the actor.

        Returns:
            The course's row, and the actor's permission on the course.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The rule refuses the actor.
        """
        course = await self._row(course_id)
        permission = await self._guard.check(actor, course_id, course, action)
        return course, permission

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


def _to_course(
    row: models.Course, allowed_actions: frozenset[CourseAction]
) -> Course:
    """Copy a course row into a `Course`, with what an actor may do to it."""
    return Course(
        id=row.id,
        name=row.name,
        timezone=ZoneInfo(row.timezone),
        allowed_actions=allowed_actions,
    )


def _with_role(
    row: models.Course, role: Role, allowed_actions: frozenset[CourseAction]
) -> CourseWithRole:
    """Copy a course row and a role into a `CourseWithRole`."""
    return CourseWithRole(
        id=row.id,
        name=row.name,
        role=role,
        allowed_actions=allowed_actions,
    )
